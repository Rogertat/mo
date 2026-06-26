"use client"

import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { toast } from "@/components/ui/use-toast"
import { ApiClient } from "@/lib/api-config"
import { ProjectPagination } from "@/components/project-pagination"
import {
  Search,
  Download,
  RefreshCw,
  LogIn,
  FolderPlus,
  UserCog,
  Tag,
  CircleCheck,
  Settings2,
  ClipboardList,
} from "lucide-react"

export type ActivityCategory =
  | "auth"
  | "project"
  | "user"
  | "audit"
  | "deploy"
  | "validate"
  | "integration"

export interface ActivityLogRow {
  id: string | number
  category: ActivityCategory
  action?: string
  description: string
  details: Record<string, unknown>
  timestamp: string
  actor_email?: string | null
}

function parseBackendTimestampToDate(iso: string): Date {
  const raw = String(iso || "").trim()
  // If backend sends naive ISO (no timezone), treat it as UTC.
  const hasTz = /([zZ]|[+-]\\d{2}:\\d{2})$/.test(raw)
  return new Date(hasTz ? raw : `${raw}Z`)
}

function formatActivityTimestamp(iso: string): string {
  const d = parseBackendTimestampToDate(iso)
  if (Number.isNaN(d.getTime())) return "—"
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d)
}

function CategoryIcon({ category }: { category: ActivityCategory }) {
  const wrap = "h-9 w-9 rounded-full border bg-muted/40 flex items-center justify-center shrink-0"
  switch (category) {
    case "auth":
      return (
        <div className={wrap}>
          <LogIn className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "project":
      return (
        <div className={wrap}>
          <FolderPlus className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "user":
      return (
        <div className={wrap}>
          <UserCog className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "audit":
      return (
        <div className={wrap}>
          <ClipboardList className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "deploy":
      return (
        <div className={wrap}>
          <Tag className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "validate":
      return (
        <div className={wrap}>
          <CircleCheck className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    case "integration":
      return (
        <div className={wrap}>
          <Settings2 className="h-4 w-4 text-muted-foreground" />
        </div>
      )
    default:
      return <div className={wrap} />
  }
}

export function SettingsActivityLog() {
  const [rows, setRows] = useState<ActivityLogRow[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [activitySearch, setActivitySearch] = useState("")
  const [categoryFilter, setCategoryFilter] = useState<ActivityCategory | "all">("all")
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  const filtered = useMemo(() => {
    const q = activitySearch.trim().toLowerCase()
    return rows.filter((r) => {
      const catOk = categoryFilter === "all" || r.category === categoryFilter
      if (!catOk) return false
      if (!q) return true
      const detailsStr = JSON.stringify(r.details).toLowerCase()
      return r.description.toLowerCase().includes(q) || detailsStr.includes(q)
    })
  }, [rows, activitySearch, categoryFilter])

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  const handleRefresh = () => {
    void fetchActivities()
  }

  const mapActivities = (activities: any[]): ActivityLogRow[] =>
    activities.map((a: any) => ({
      id: a.id,
      category: (a.category as ActivityCategory) ?? "project",
      action: a.action,
      description: a.description ?? "",
      details: (a.details ?? {}) as Record<string, unknown>,
      timestamp: a.created_at ?? new Date().toISOString(),
      actor_email: a.actor_email ?? null,
    }))

  const fetchAllActivitiesForExport = async (): Promise<ActivityLogRow[]> => {
    const batchSize = 500
    const maxRows = 20000
    const allRows: ActivityLogRow[] = []
    let skip = 0

    while (allRows.length < maxRows) {
      const res = await ApiClient.get<{ activities?: any[] }>("/activity", {
        category: categoryFilter,
        search: activitySearch || undefined,
        skip,
        limit: batchSize,
      })

      const activities = Array.isArray(res?.activities) ? res.activities : []
      if (activities.length === 0) break

      allRows.push(...mapActivities(activities))
      if (activities.length < batchSize) break
      skip += activities.length
    }

    return allRows
  }

  const handleExport = async () => {
    setIsExporting(true)
    try {
      const exportRows = await fetchAllActivitiesForExport()

      if (exportRows.length === 0) {
        toast({
          title: "Nothing to export",
          description: "Adjust filters or add activities first.",
          variant: "destructive",
        })
        return
      }

      const header = ["timestamp", "category", "description", "details"]
      const lines = [
        header.join(","),
        ...exportRows.map((r) => {
          const cells = [
            r.timestamp,
            r.category,
            r.description.replace(/"/g, '""'),
            JSON.stringify(r.details).replace(/"/g, '""'),
          ]
          return cells.map((c) => `"${c}"`).join(",")
        }),
      ]
      const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" })
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `activity-log-${new Date().toISOString().slice(0, 10)}.csv`
      a.click()
      URL.revokeObjectURL(url)
      toast({
        title: "Exported",
        description: `${exportRows.length} row(s) downloaded as CSV.`,
        variant: "default",
      })
    } catch (e: any) {
      toast({
        title: "Export failed",
        description: e?.message ?? "Failed to fetch activities for export.",
        variant: "destructive",
      })
    } finally {
      setIsExporting(false)
    }
  }

  const fetchActivities = async () => {
    setIsLoading(true)
    try {
      const res = await ApiClient.get<{ activities?: any[] }>("/activity", {
        category: categoryFilter,
        search: activitySearch || undefined,
        skip: 0,
        limit: 200,
      })
      const activities = Array.isArray(res?.activities) ? res.activities : []
      const mapped: ActivityLogRow[] = mapActivities(activities)
      setRows(mapped)
    } catch (e: any) {
      toast({
        title: "Failed to load activities",
        description: e?.message ?? "Please login again and try refresh.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void fetchActivities()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    setCurrentPage(1)
  }, [activitySearch, categoryFilter, pageSize])

  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages)
    }
  }, [currentPage, totalPages])

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-1 max-w-2xl">
          <h3 className="text-2xl font-semibold tracking-tight">Activity Log</h3>
          <p className="text-sm text-muted-foreground">
            View actions performed by your account. Export logs for compliance audits. Live data will appear here when
            the activity API is connected.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Button type="button" variant="outline" className="h-10" onClick={() => void handleExport()} disabled={isExporting}>
            <Download className="h-4 w-4 mr-2" />
            {isExporting ? "Exporting..." : "Export"}
          </Button>
          <Button type="button" variant="outline" className="h-10" onClick={handleRefresh}>
            <RefreshCw className="h-4 w-4 mr-2" />
            {isLoading ? "Refreshing..." : "Refresh"}
          </Button>
        </div>
      </div>

      <div className="flex flex-col md:flex-row md:items-center gap-3">
        <div className="relative w-full md:flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search activities..."
            value={activitySearch}
            onChange={(e) => setActivitySearch(e.target.value)}
          />
        </div>
        <Select value={categoryFilter} onValueChange={(v) => setCategoryFilter(v as ActivityCategory | "all")}>
          <SelectTrigger className="w-full md:w-[200px]">
            <SelectValue placeholder="All Activities" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Activities</SelectItem>
            <SelectItem value="auth">Login</SelectItem>
            <SelectItem value="project">Project</SelectItem>
            <SelectItem value="user">User management</SelectItem>
            <SelectItem value="audit">Audit</SelectItem>
            <SelectItem value="deploy">Deploy</SelectItem>
            <SelectItem value="validate">Validate</SelectItem>
            <SelectItem value="integration">Integration</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
        <Table>
          <TableHeader>
            <TableRow className="website-list-table-head border-b border-[#D1D5DB] hover:bg-transparent">
              <TableHead className="dashboard-table-head w-[72px] px-4 py-3.5">Action</TableHead>
              <TableHead className="dashboard-table-head px-4 py-3.5 text-left font-semibold">Description</TableHead>
              <TableHead className="dashboard-table-head min-w-[200px] px-4 py-3.5 text-left font-semibold">Details</TableHead>
              <TableHead className="dashboard-table-head w-[140px] px-4 py-3.5 text-right font-semibold">Timestamp</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4} className="h-24 text-center text-muted-foreground">
                  {isLoading ? "Loading activities..." : "No activities match your filters."}
                </TableCell>
              </TableRow>
            ) : (
              paginatedRows.map((row, i) => (
                <TableRow
                  key={row.id}
                  className={[
                    "border-b border-[#E5E7EB] hover:bg-muted/30",
                    i % 2 === 1 ? "bg-muted/10" : "",
                  ].join(" ")}
                >
                  <TableCell className="px-4 py-3.5 align-middle">
                    <CategoryIcon category={row.category} />
                  </TableCell>
                  <TableCell className="px-4 py-3.5 font-medium align-middle">{row.description}</TableCell>
                  <TableCell className="px-4 py-3.5 align-middle">
                    <pre className="text-xs font-mono text-muted-foreground whitespace-pre-wrap break-all max-w-xl">
                      {JSON.stringify(row.details)}
                    </pre>
                  </TableCell>
                  <TableCell className="px-4 py-3.5 text-sm text-muted-foreground text-right align-middle whitespace-nowrap">
                    {formatActivityTimestamp(row.timestamp)}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      <ProjectPagination
        currentPage={currentPage}
        totalPages={totalPages}
        totalCount={filtered.length}
        pageSize={pageSize}
        onPageChange={setCurrentPage}
        onPageSizeChange={setPageSize}
      />
    </div>
  )
}

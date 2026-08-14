"use client"

import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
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

import { useRegionalTime } from "@/context/regional-time-context"

function CategoryIcon({ category }: Readonly<{ category: ActivityCategory }>) {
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
  const { formatDateTime } = useRegionalTime()
  const [rows, setRows] = useState<ActivityLogRow[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [activitySearch, setActivitySearch] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")
  const [categoryFilter, setCategoryFilter] = useState<ActivityCategory | "all">("all")
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [totalCount, setTotalCount] = useState(0)
  const [totalPages, setTotalPages] = useState(1)

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(activitySearch.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [activitySearch])

  useEffect(() => {
    setCurrentPage(1)
  }, [debouncedSearch, categoryFilter, pageSize])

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
    let page = 1

    while (allRows.length < maxRows) {
      const res = await ApiClient.get<{
        activities?: any[]
        count?: number
        page?: number
        page_size?: number
        total_pages?: number
      }>("/activity", {
        category: categoryFilter,
        search: debouncedSearch || undefined,
        page,
        page_size: batchSize,
      })

      const activities = Array.isArray(res?.activities) ? res.activities : []
      if (activities.length === 0) break

      allRows.push(...mapActivities(activities))
      const pages = Number(res?.total_pages ?? 1)
      if (page >= pages || activities.length < batchSize) break
      page += 1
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
      const res = await ApiClient.get<{
        activities?: any[]
        count?: number
        page?: number
        page_size?: number
        total_pages?: number
      }>("/activity", {
        category: categoryFilter,
        search: debouncedSearch || undefined,
        page: currentPage,
        page_size: pageSize,
      })
      const activities = Array.isArray(res?.activities) ? res.activities : []
      setRows(mapActivities(activities))
      const count = Number(res?.count ?? activities.length)
      setTotalCount(count)
      setTotalPages(Number(res?.total_pages) || Math.max(1, Math.ceil(count / pageSize)))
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
  }, [currentPage, pageSize, debouncedSearch, categoryFilter])

  const paginatedRows = rows

  return (
    <div className="space-y-4">
      <div className="relative z-20 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="max-w-2xl space-y-1">
          <h3 className="text-base font-semibold text-[#202124]">Activity Log</h3>
          <p className="text-sm text-[#5F6368]">
            View actions performed by your account and export logs for compliance audits.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <div className="relative min-w-[200px] flex-1 sm:w-[280px] sm:flex-none">
            <Search
              className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
              strokeWidth={1.5}
            />
            <Input
              type="search"
              className="h-10 w-full rounded-md border-[#E5E7EB] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
              placeholder="Search activities..."
              value={activitySearch}
              onChange={(e) => setActivitySearch(e.target.value)}
            />
          </div>
          <Select value={categoryFilter} onValueChange={(v) => setCategoryFilter(v as ActivityCategory | "all")}>
            <SelectTrigger className="h-10 w-full rounded-md border-[#E5E7EB] bg-white shadow-none md:w-[200px]">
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
          <Button
            type="button"
            variant="outline"
            className="h-10 rounded-md border-[#E5E7EB] shadow-none"
            onClick={() => void handleExport()}
            disabled={isExporting}
          >
            <Download className="mr-2 h-4 w-4" />
            {isExporting ? "Exporting..." : "Export"}
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-10 rounded-md border-[#E5E7EB] shadow-none"
            onClick={handleRefresh}
          >
            <RefreshCw className="mr-2 h-4 w-4" />
            {isLoading ? "Refreshing..." : "Refresh"}
          </Button>
        </div>
      </div>

      <div className="relative z-0 w-full overflow-x-auto rounded-lg border border-[#E5E7EB] bg-white">
        <table className="w-full min-w-[720px] border-collapse">
          <thead>
            <tr className="bg-[#F3F4F6]">
              <th className="w-[72px] border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                Action
              </th>
              <th className="border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                Description
              </th>
              <th className="min-w-[200px] border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black">
                Details
              </th>
              <th className="w-[140px] border-b border-[#E5E7EB] px-4 py-3.5 text-right align-middle text-[14px] font-bold text-black">
                Timestamp
              </th>
            </tr>
          </thead>
          <tbody>
            {totalCount === 0 ? (
              <tr className="bg-white">
                <td
                  colSpan={4}
                  className="border-b border-[#E5E7EB] px-4 py-8 text-center align-middle text-sm text-[#5F6368]"
                >
                  {isLoading ? "Loading activities..." : "No activities match your filters."}
                </td>
              </tr>
            ) : (
              paginatedRows.map((row, i) => (
                <tr
                  key={row.id}
                  className={[
                    "group h-12 transition-colors hover:bg-[#F3F4F6]",
                    i % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white",
                  ].join(" ")}
                >
                  <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                    <CategoryIcon category={row.category} />
                  </td>
                  <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px] font-medium text-[#202124]">
                    {row.description}
                  </td>
                  <td className="border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]">
                    <pre className="max-w-xl whitespace-pre-wrap break-all font-mono text-[14px] text-[#5F6368]">
                      {JSON.stringify(row.details)}
                    </pre>
                  </td>
                  <td className="whitespace-nowrap border-b border-[#E5E7EB] px-4 py-3.5 text-right align-middle text-[14px] text-[#5F6368]">
                    {formatDateTime(row.timestamp) || "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <ProjectPagination
        currentPage={currentPage}
        totalPages={totalPages}
        totalCount={totalCount}
        pageSize={pageSize}
        onPageChange={setCurrentPage}
        onPageSizeChange={setPageSize}
      />
    </div>
  )
}

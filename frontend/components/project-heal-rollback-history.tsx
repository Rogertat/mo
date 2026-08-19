"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { History, Loader2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"
import { useRegionalTime } from "@/context/regional-time-context"
import {
  getProjectHealRollbackHistory,
  type ProjectHealRollbackHistoryItem,
} from "@/lib/api/heal-history-api"

type HistoryFilter = "all" | "heal" | "rollback"

type ProjectHealRollbackHistoryProps = Readonly<{
  projectId: number | null | undefined
  trigger?: "icon" | "button"
  className?: string
  disabled?: boolean
}>

const HEAL_ACTIONS = new Set(["heal", "heal_started", "heal_failed"])

function actionLabel(action: string): string {
  const value = String(action || "").trim().toLowerCase()
  if (value === "rollback") return "Rollback"
  if (value === "recheck") return "Recheck"
  if (value === "heal_started") return "Heal started"
  if (value === "heal_failed") return "Heal failed"
  return "Heal"
}

function platformLabel(platform: string): string {
  const value = String(platform || "").trim().toLowerCase()
  if (value === "gtm") return "GTM"
  if (value === "aep_websdk" || value === "aep") return "AEP Web SDK"
  if (value === "adobe_launch" || value === "adobe") return "Adobe Launch"
  return platform || "—"
}

function statusBadgeVariant(
  status: string
): "completed" | "failed" | "running" | "pending" | "outline" {
  const value = String(status || "").trim().toLowerCase()
  if (value === "completed" || value === "rolled_back" || value === "verified") return "completed"
  if (value === "failed") return "failed"
  if (value === "running") return "running"
  if (value === "partial") return "pending"
  return "outline"
}

function matchesFilter(item: ProjectHealRollbackHistoryItem, filter: HistoryFilter): boolean {
  const action = String(item.action || "").trim().toLowerCase()
  if (filter === "heal") return HEAL_ACTIONS.has(action)
  if (filter === "rollback") return action === "rollback"
  return true
}

function executionSummary(details: Record<string, unknown> | null | undefined): string {
  if (!details || typeof details !== "object") return "—"
  const parts: string[] = []
  if (details.rolled_back === true) parts.push("rolled back")
  if (details.partial === true) parts.push("partial")
  const deployStatus = details.deploy_status
  if (typeof deployStatus === "string" && deployStatus.trim()) {
    parts.push(`deploy ${deployStatus}`)
  }
  const verification = details.verification
  if (verification && typeof verification === "object") {
    const score = (verification as Record<string, unknown>).score_delta
    if (typeof score === "number") parts.push(`score Δ ${score}`)
  }
  const error = details.error || details.deploy_error
  if (typeof error === "string" && error.trim()) {
    parts.push(error.trim().slice(0, 80))
  }
  const created = details.created_counts
  if (created && typeof created === "object") {
    const rules = (created as Record<string, unknown>).rules
    if (typeof rules === "number") parts.push(`${rules} rules`)
  }
  return parts.length ? parts.join(" · ") : "—"
}

function historyRowKey(item: ProjectHealRollbackHistoryItem, index: number): string {
  return [
    item.id,
    item.platform,
    item.action,
    item.implementation_id ?? "",
    item.created_at ?? "",
    index,
  ].join(":")
}

export function ProjectHealRollbackHistory({
  projectId,
  trigger = "button",
  className,
  disabled = false,
}: ProjectHealRollbackHistoryProps) {
  const { formatDate, formatTime } = useRegionalTime()
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState<HistoryFilter>("all")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [items, setItems] = useState<ProjectHealRollbackHistoryItem[]>([])
  const loadRequestRef = useRef(0)
  const resolvedProjectId =
    typeof projectId === "number" && Number.isFinite(projectId) && projectId > 0
      ? projectId
      : null

  const loadHistory = useCallback(async (projectIdToLoad: number) => {
    const requestId = ++loadRequestRef.current
    setLoading(true)
    setError(null)
    try {
      const response = await getProjectHealRollbackHistory(projectIdToLoad, { limit: 500 })
      if (requestId !== loadRequestRef.current) return
      setItems(Array.isArray(response.items) ? response.items : [])
    } catch (loadError) {
      if (requestId !== loadRequestRef.current) return
      setItems([])
      setError(loadError instanceof Error ? loadError.message : "Failed to load history")
    } finally {
      if (requestId === loadRequestRef.current) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    if (!open || !resolvedProjectId) return
    void loadHistory(resolvedProjectId)
  }, [open, resolvedProjectId, loadHistory])

  useEffect(() => {
    if (open) return
    loadRequestRef.current += 1
    setLoading(false)
    setError(null)
    setItems([])
    setFilter("all")
  }, [open, resolvedProjectId])

  const visibleItems = useMemo(
    () => items.filter((item) => matchesFilter(item, filter)),
    [filter, items]
  )

  const handleOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen)
  }

  if (!resolvedProjectId) return null

  return (
    <>
      {trigger === "icon" ? (
        <button
          type="button"
          className={cn(
            "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#6B7280] transition-colors hover:border-[#198754]/30 hover:bg-[#E8F5EE] hover:text-[#198754] disabled:cursor-not-allowed disabled:opacity-50",
            className
          )}
          title="Heal and Rollback History"
          disabled={disabled}
          onClick={(event) => {
            event.stopPropagation()
            setOpen(true)
          }}
        >
          <History className="h-3.5 w-3.5" strokeWidth={2} />
        </button>
      ) : (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className={cn(
            "h-9 rounded-md border-[#E5E7EB] bg-white shadow-none hover:bg-[#F9FAFB]",
            className
          )}
          disabled={disabled}
          onClick={(event) => {
            event.stopPropagation()
            setOpen(true)
          }}
        >
          <History className="mr-2 h-4 w-4" />
          Heal & Rollback History
        </Button>
      )}

      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent className="z-[120] max-h-[85vh] w-[96vw] max-w-5xl overflow-hidden">
          <DialogHeader>
            <DialogTitle>Heal and Rollback History</DialogTitle>
            <DialogDescription>
              Scoped to this Project ID ({resolvedProjectId}). Newest first.
            </DialogDescription>
          </DialogHeader>

          <div className="flex flex-wrap items-center gap-2">
            {(["all", "heal", "rollback"] as const).map((option) => (
              <button
                key={option}
                type="button"
                className={cn(
                  "rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors",
                  filter === option
                    ? "border-[#198754] bg-[#E8F5EE] text-[#157347]"
                    : "border-[#E5E7EB] bg-white text-[#5F6368] hover:bg-[#F9FAFB]"
                )}
                onClick={() => setFilter(option)}
              >
                {option === "all" ? "All" : option === "heal" ? "Heal" : "Rollback"}
              </button>
            ))}
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-[#5F6368]">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading history…
            </div>
          ) : null}

          {!loading && error ? (
            <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          ) : null}

          {!loading && !error && visibleItems.length === 0 ? (
            <p className="py-10 text-center text-sm text-[#5F6368]">
              No heal or rollback history for this project yet.
            </p>
          ) : null}

          {!loading && !error && visibleItems.length > 0 ? (
            <div className="max-h-[52vh] overflow-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Timestamp</TableHead>
                    <TableHead>Action</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Platform</TableHead>
                    <TableHead>Page URL</TableHead>
                    <TableHead>User</TableHead>
                    <TableHead>Implementation ID</TableHead>
                    <TableHead>Details</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visibleItems.map((item, index) => (
                    <TableRow key={historyRowKey(item, index)}>
                      <TableCell className="whitespace-nowrap text-xs text-[#5F6368]">
                        {item.created_at ? (
                          <>
                            <div>{formatDate(item.created_at)}</div>
                            <div>{formatTime(item.created_at)}</div>
                          </>
                        ) : (
                          "—"
                        )}
                      </TableCell>
                      <TableCell className="text-sm font-medium">
                        {actionLabel(item.action)}
                      </TableCell>
                      <TableCell>
                        <Badge variant={statusBadgeVariant(item.status)} size="sm">
                          {item.status || "—"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-sm">{platformLabel(item.platform)}</TableCell>
                      <TableCell className="max-w-[220px] truncate text-xs text-[#5F6368]" title={item.page_url || ""}>
                        {item.page_url || "—"}
                      </TableCell>
                      <TableCell className="max-w-[160px] truncate text-xs text-[#5F6368]">
                        {item.actor_email || "—"}
                      </TableCell>
                      <TableCell className="max-w-[180px] truncate font-mono text-xs">
                        {item.implementation_id || "—"}
                      </TableCell>
                      <TableCell className="max-w-[220px] truncate text-xs text-[#5F6368]">
                        {executionSummary(item.execution_details)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  )
}

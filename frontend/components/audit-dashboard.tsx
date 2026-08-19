"use client"

import { useState, useEffect, useMemo, useCallback, useRef } from "react"
import { useNavigate } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { AlertTriangle, RefreshCw, FileDown, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown, X, Eye, Filter, ChevronUp, ChevronDown, RotateCcw, Play, CircleHelp, Trash2, History } from "lucide-react"
import { useRegionalTime } from "@/context/regional-time-context"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { AddDevTestUrlsDialog } from "./add-dev-test-urls-dialog"
import { ProjectHealRollbackHistory } from "./project-heal-rollback-history"
import { AuditApiService } from "@/lib/audit-api"
import {
  transformAuditData,
  generateCSVReport,
  generateXLSXReport,
  generatePDFReport,
  downloadFile,
  generateFilename,
} from "@/lib/audit-export-utils"
import { ProjectPagination } from "@/components/project-pagination"
import { StatCardValue } from "@/components/stat-card-value"
import { useToast } from "@/components/ui/use-toast"
import { cn } from "@/lib/utils"
import {
  normalizeAuditTypeValue,
  resolveAuditTypeFromTechnicalDetails,
} from "@/lib/audit-reaudit-dialog-types"
import { buildAuditResultsPageUrl } from "@/lib/audit-multi-platform"
import type { AuditType } from "@/lib/audit-api"
import {
  buildAuditDashboardRows,
  canDeleteDashboardRow,
  collectDashboardRowAuditIds,
  type AuditDashboardTableRow,
} from "@/lib/audit-dashboard-rows"
import { extractDomain } from "@/lib/dashboard-ui"
import { isRunningDbStatus, isTerminalDashboardStatus } from "@/lib/audit-project-status"
import { isTerminalAuditOverallStatus } from "@/lib/audit-in-progress-polling"
import {
  logUiResultsError,
  logUiResultsLoaded,
  summarizeRowStatuses,
} from "@/lib/ui-scan-trace"
import {
  anySourceIndicatesAepWebSdk,
  appendAepWebSdkToLabel,
} from "@/lib/quick-scan-detected-tools"
import { canRunAudit, getStoredUserRole } from "@/lib/user-roles"
import { asString, firstString } from "@/lib/as-string"
import { AuditPlatformIcon } from "@/components/ui/audit-platform-icon"

/** Project list item shape used by audit dashboard (includes latest_status, latest_health_score from API). */
type AuditProjectItem = AuditDashboardTableRow & {
  id: number
  title?: string
  project_name?: string
  latest_health_score?: number
  latest_audit_session_id?: string
  project_dev_url?: string
  project_qa_url?: string
  project_domain_url?: string
  website_url?: string
  url_count?: number | null
  [key: string]: unknown
}

interface AuditDashboardProps {
  readonly onStartAudit: (
    projectName?: string,
    url?: string,
    options?: { preferredAuditType?: "adobe_launch" | "aep_websdk" | "gtm" }
  ) => void
  readonly projectId?: number
  readonly projectName?: string
  readonly projects?: AuditProjectItem[]
  readonly isLoading?: boolean
  readonly onProjectRefresh?: () => void
}

const AUDIT_DASHBOARD_PAGINATION_KEY = "audit_dashboard_pagination"
const PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const

/** Share identical in-flight dashboard GETs (React StrictMode double-mount). */
const inflightDashboardByKey = new Map<string, Promise<unknown>>()

function readStoredPagination(): { page: number; pageSize: number } {
  try {
    if (typeof window === "undefined") return { page: 1, pageSize: 10 }
    const raw = sessionStorage.getItem(AUDIT_DASHBOARD_PAGINATION_KEY)
    if (!raw) return { page: 1, pageSize: 10 }
    const parsed = JSON.parse(raw) as { page?: unknown; pageSize?: unknown }
    const page = Number(parsed?.page)
    const pageSize = Number(parsed?.pageSize)
    return {
      page: Number.isFinite(page) && page >= 1 ? Math.floor(page) : 1,
      pageSize: PAGE_SIZE_OPTIONS.includes(pageSize as (typeof PAGE_SIZE_OPTIONS)[number])
        ? pageSize
        : 10,
    }
  } catch {
    return { page: 1, pageSize: 10 }
  }
}

function writeStoredPagination(page: number, pageSize: number) {
  try {
    if (typeof window === "undefined") return
    sessionStorage.setItem(
      AUDIT_DASHBOARD_PAGINATION_KEY,
      JSON.stringify({ page, pageSize })
    )
  } catch {
    // Ignore quota / private-mode failures.
  }
}

async function getDashboardDeduped<T>(
  key: string,
  fetcher: () => Promise<T>,
  force = false
): Promise<T> {
  if (!force) {
    const existing = inflightDashboardByKey.get(key)
    if (existing) return existing as Promise<T>
  }
  const pending = fetcher().finally(() => {
    if (inflightDashboardByKey.get(key) === pending) {
      inflightDashboardByKey.delete(key)
    }
  })
  inflightDashboardByKey.set(key, pending)
  return pending
}

function readPersistedAuditTypeBySession(): Record<string, string> {
  try {
    const raw = localStorage.getItem("audit_type_by_session_id")
    const parsed = raw ? JSON.parse(raw) : {}
    return parsed && typeof parsed === "object" ? (parsed as Record<string, string>) : {}
  } catch {
    return {}
  }
}

function resolveDashboardSort(
  sortColumn: string | null,
  sortDirection: "asc" | "desc"
): string {
  if (sortColumn === "score") {
    return sortDirection === "asc" ? "health_asc" : "health_desc"
  }
  if (sortColumn === "audited") {
    return sortDirection === "asc" ? "oldest" : "newest"
  }
  return "newest"
}

type DashboardSortColumn =
  | "website"
  | "urlCount"
  | "detected"
  | "selected"
  | "scan"
  | "audited"
  | "score"
  | "status"

function applyDashboardSummary(
  summary: Record<string, unknown>,
  setServerSummary: (value: {
    completed: number
    completedThisMonth: number
    yetToStart: number
    cancelled: number
    cancelledThisQuarter: number
    actionNeeded: number
  }) => void
): void {
  if ((summary as { summary_deferred?: boolean }).summary_deferred) return
  setServerSummary({
    completed: Number(summary.completed ?? 0),
    completedThisMonth: Number(summary.completed_this_month ?? 0),
    yetToStart: Number(summary.yet_to_start ?? 0),
    cancelled: Number(summary.cancelled ?? 0),
    cancelledThisQuarter: Number(summary.cancelled_this_quarter ?? 0),
    actionNeeded: Number(summary.action_needed ?? 0),
  })
}

function auditButtonTitle(
  noAnalytics: boolean,
  inProgress: boolean,
  idleTitle: string
): string {
  if (noAnalytics) {
    return "No analytics implementation detected for this site"
  }
  if (inProgress) {
    return "This audit is already in progress."
  }
  return idleTitle
}

function displayAnalyticsToolLabel(toolRaw: unknown): string {
  const tool = asString(toolRaw)
  const lower = tool.toLowerCase()
  if (lower === "adobe experience platform web sdk" || lower.includes("experience platform web sdk")) {
    return "AEP"
  }
  if (lower === "aep web sdk" || lower === "adobe web sdk") return "AEP"
  return tool
}

function formatDetectedAuditTypesLabel(types: string[]): string {
  const normalized = Array.from(
    new Set((types ?? []).map((t) => asString(t).toLowerCase()).filter(Boolean))
  )
  const labels: string[] = []
  if (normalized.includes("gtm")) labels.push("Google Tag Manager")
  if (normalized.includes("adobe_launch")) labels.push("Adobe Launch")
  if (normalized.includes("aep_websdk")) labels.push("AEP Web SDK")
  return labels.length > 0 ? labels.join(" + ") : "Not specified"
}

function getSelectedToolLabel(project: any): string {
  if (
    project?.is_multi_platform &&
    Array.isArray(project.latest_audit_types) &&
    project.latest_audit_types.length > 1
  ) {
    return formatDetectedAuditTypesLabel(project.latest_audit_types)
  }
  const runType = asString(project?.latest_audit_type).toLowerCase()
  if (runType === "gtm") return "Google Tag Manager"
  if (runType === "aep_websdk") return "AEP"
  if (runType === "launch" || runType === "adobe_launch") return "Adobe Launch"
  if (project?.project_analytics_tool) {
    return displayAnalyticsToolLabel(project.project_analytics_tool)
  }
  return "Not specified"
}

function extractNormalizedTypeKeys(types: string[]): string[] {
  const normalized = Array.from(
    new Set((types ?? []).map((t) => asString(t).toLowerCase()).filter(Boolean))
  )
  const keys: string[] = []
  if (normalized.includes("gtm")) keys.push("gtm")
  if (normalized.includes("adobe_launch")) keys.push("adobe_launch")
  if (normalized.includes("aep_websdk")) keys.push("aep_websdk")
  return keys
}

function getSelectedTypeKeys(project: any): string[] {
  if (
    project?.is_multi_platform &&
    Array.isArray(project.latest_audit_types) &&
    project.latest_audit_types.length > 1
  ) {
    return extractNormalizedTypeKeys(project.latest_audit_types)
  }
  const runType = asString(project?.latest_audit_type).toLowerCase()
  if (runType === "gtm") return ["gtm"]
  if (runType === "launch" || runType === "adobe_launch") return ["adobe_launch"]
  if (runType === "aep_websdk") return ["aep_websdk"]
  return []
}

function resolveDetectedToolsBaseLabel(
  project: any,
  storedTypes: string[] | undefined
): string {
  if (
    project?.is_multi_platform &&
    Array.isArray(project.latest_audit_types) &&
    project.latest_audit_types.length > 0
  ) {
    return formatDetectedAuditTypesLabel(project.latest_audit_types)
  }
  if (Array.isArray(storedTypes) && storedTypes.length > 0) {
    return formatDetectedAuditTypesLabel(storedTypes)
  }
  if (project?.project_detected_tools) {
    return asString(project.project_detected_tools)
  }
  if (project?.project_analytics_tool) {
    return displayAnalyticsToolLabel(project.project_analytics_tool)
  }
  return "Not specified"
}

export function AuditDashboard({ onStartAudit, projectId, projectName, projects = [], isLoading = false, onProjectRefresh }: AuditDashboardProps) {
  const navigate = useNavigate()
  const { toast } = useToast()
  const { formatDate } = useRegionalTime()
  // Viewer, editor, and admin may Diagnose / re-audit / cancel. Heal stays gated elsewhere.
  const canRunAuditUser = canRunAudit(getStoredUserRole())
  const [platformFilter, setPlatformFilter] = useState<string>("all")
  const [analyticsToolFilter, setAnalyticsToolFilter] = useState<string>("")
  const [statusFilter, setStatusFilter] = useState<string>("all-status")
  const [actionNeededFilter, setActionNeededFilter] = useState<boolean>(false)
  const [sortColumn, setSortColumn] = useState<DashboardSortColumn | null>("audited")
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("desc")
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [searchTerm, setSearchTerm] = useState<string>("")
  const [debouncedSearch, setDebouncedSearch] = useState<string>("")
  const [tableRows, setTableRows] = useState<AuditProjectItem[]>([])
  const [totalCount, setTotalCount] = useState(0)
  const [isTableLoading, setIsTableLoading] = useState(true)
  const [serverSummary, setServerSummary] = useState<{
    completed: number
    completedThisMonth: number
    yetToStart: number
    cancelled: number
    cancelledThisQuarter: number
    actionNeeded: number
  }>({
    completed: 0,
    completedThisMonth: 0,
    yetToStart: 0,
    cancelled: 0,
    cancelledThisQuarter: 0,
    actionNeeded: 0,
  })
  const [cancellingAudit, setCancellingAudit] = useState<string | null>(null)
  const [showCancelDialog, setShowCancelDialog] = useState<boolean>(false)
  const [projectToCancel, setProjectToCancel] = useState<AuditProjectItem | null>(null)
  const [showDeleteDialog, setShowDeleteDialog] = useState<boolean>(false)
  const [projectToDelete, setProjectToDelete] = useState<AuditProjectItem | null>(null)
  const [deletingScanKey, setDeletingScanKey] = useState<string | null>(null)
  const [showDevTestUrlsDialog, setShowDevTestUrlsDialog] = useState<boolean>(false)
  const [projectForUrls, setProjectForUrls] = useState<AuditProjectItem | null>(null)
  const [expandedProjects] = useState<Set<number>>(new Set())
  const initialPagination = useRef(readStoredPagination()).current
  const [currentPage, setCurrentPage] = useState<number>(initialPagination.page)
  const [pageSize, setPageSize] = useState<number>(initialPagination.pageSize)
  const [totalPages, setTotalPages] = useState<number>(1)
  const refreshTokenRef = useRef(0)
  const skipNextPageResetRef = useRef(true)
  const [detectedAuditTypesByProject, setDetectedAuditTypesByProject] = useState<Record<string, string[]>>({})

  // Commented out - summary feature not currently used (referenced in commented-out UI sections)
  // useEffect(() => {
  //   loadSummary()
  // }, [])

  // const loadSummary = async () => {
  //   try {
  //     setLoadingSummary(true)
  //     setErrorSummary(null)
  //     const summaryData = await AuditApiService.getAuditSummary()
  //     setSummary(summaryData)
  //   } catch (err) {
  //     console.error("Error loading audit summary:", err)
  //     setErrorSummary("Failed to load audit summary.")
  //   } finally {
  //     setLoadingSummary(false)
  //   }
  // }

  const getHealthColor = (score: number) => {
    if (score >= 80) return "text-[#198754]"
    if (score >= 60) return "text-[#D97706]"
    return "text-[#DC3545]"
  }

  const getHealthStrokeColor = (score: number) => {
    if (score >= 80) return "#198754"
    if (score >= 60) return "#D97706"
    return "#DC3545"
  }

  const getScoreSpeedometerPath = (startAngle: number, endAngle: number) => {
    const radius = 18
    const centerX = 22
    const centerY = 22
    const startRad = (startAngle * Math.PI) / 180
    const endRad = (endAngle * Math.PI) / 180
    const startX = centerX + radius * Math.cos(startRad - Math.PI)
    const startY = centerY + radius * Math.sin(startRad - Math.PI)
    const endX = centerX + radius * Math.cos(endRad - Math.PI)
    const endY = centerY + radius * Math.sin(endRad - Math.PI)
    const largeArc = endAngle - startAngle > 180 ? 1 : 0
    return `M ${startX} ${startY} A ${radius} ${radius} 0 ${largeArc} 1 ${endX} ${endY}`
  }

  const getStatusColor = (status: string) => {
    if (status === "Completed") return "rounded-full border-0 bg-[#198754] text-white hover:!bg-[#198754]"
    if (status === "In Progress") return "rounded-full border-0 bg-[#1565C0] text-white hover:!bg-[#1565C0]"
    if (status === "Cancelled") return "rounded-full border-0 bg-[#EF6C00] text-white hover:!bg-[#EF6C00]"
    if (status === "Failed") return "rounded-full border-0 bg-[#C62828] text-white hover:!bg-[#C62828]"
    if (status === "Yet to start") return "rounded-full border-0 bg-[#4B5563] text-white hover:!bg-[#4B5563]"
    return "rounded-full border-0 bg-[#4B5563] text-white hover:!bg-[#4B5563]"
  }

  // Keep a single status resolver so cards, filters, and table rows never disagree.
  const getResolvedProjectStatus = (project: any): string => {
    const raw = typeof project?.latest_status === "string" ? project.latest_status.trim() : ""
    return raw ?? "Yet to start"
  }

  const getDetectedToolsLabel = (project: any): string => {
    const key = asString(project?.id)
    const storedTypes = detectedAuditTypesByProject[key]
    const base = resolveDetectedToolsBaseLabel(project, storedTypes)
    const hasAep = anySourceIndicatesAepWebSdk(
      [project?.latest_audit_types, storedTypes],
      [project?.latest_audit_type, project?.project_detected_tools, project?.project_analytics_tool]
    )
    if (hasAep) return appendAepWebSdkToLabel(base)
    return base
  }

  useEffect(() => {
    const loadFromStorage = () => {
      try {
        const raw = localStorage.getItem("detected_audit_types_by_project")
        const parsed = raw ? JSON.parse(raw) : {}
        setDetectedAuditTypesByProject(parsed && typeof parsed === "object" ? parsed : {})
      } catch {
        setDetectedAuditTypesByProject({})
      }
    }
    loadFromStorage()
    if (typeof window === "undefined") return
    window.addEventListener("detected_audit_types_updated", loadFromStorage)
    return () => window.removeEventListener("detected_audit_types_updated", loadFromStorage)
  }, [projects])

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchTerm.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [searchTerm])

  // Persist page so remount after audit / navigation restores the same page.
  useEffect(() => {
    writeStoredPagination(currentPage, pageSize)
  }, [currentPage, pageSize])

  // Reset to page 1 only when filters change — not on initial mount (would wipe restored page).
  useEffect(() => {
    if (skipNextPageResetRef.current) {
      skipNextPageResetRef.current = false
      return
    }
    setCurrentPage(1)
  }, [debouncedSearch, platformFilter, analyticsToolFilter, statusFilter, actionNeededFilter, sortColumn, sortDirection, pageSize])

  const normalizeAuditType = useCallback((value: unknown): AuditType | "" => {
    return normalizeAuditTypeValue(value) as AuditType | ""
  }, [])

  const loadDashboardPage = useCallback(async (options?: { force?: boolean }) => {
    const token = ++refreshTokenRef.current
    const force = Boolean(options?.force)
    setIsTableLoading(true)
    try {
      const persistedAuditTypeBySession = readPersistedAuditTypeBySession()
      const sort = resolveDashboardSort(sortColumn, sortDirection)

      const requestKey = JSON.stringify({
        page: currentPage,
        pageSize,
        q: debouncedSearch ?? "",
        platform: platformFilter,
        analytics_tool: analyticsToolFilter ?? "",
        status: actionNeededFilter ? "" : statusFilter,
        action_needed: actionNeededFilter,
        sort,
      })

      const dashboard = await getDashboardDeduped(
        requestKey,
        () =>
          AuditApiService.getAuditDashboard({
            // One row per project (matches buildAuditDashboardRows latestOnly).
            // Backend loads LIMIT 1 audits for filter/summary, then full page audits only.
            per_project_limit: 30,
            page: currentPage,
            page_size: pageSize,
            q: debouncedSearch ?? undefined,
            platform: platformFilter !== "all" ? platformFilter : undefined,
            analytics_tool: analyticsToolFilter ?? undefined,
            status: actionNeededFilter ? undefined : statusFilter,
            action_needed: actionNeededFilter ?? undefined,
            sort,
          }),
        force
      )
      if (token !== refreshTokenRef.current) return

      const list = Array.isArray(dashboard?.projects) ? dashboard.projects : []
      // The backend already returns one project per table row when paginated.
      // Use latestOnly:true so buildAuditDashboardRows picks the attached audit.
      const rows = buildAuditDashboardRows(list, normalizeAuditType, persistedAuditTypeBySession, {
        latestOnly: true,
      })
      setTableRows(rows as AuditProjectItem[])
      const serverCount = Number(dashboard?.total_records ?? dashboard?.count ?? rows.length)
      setTotalCount(serverCount)
      const serverPages =
        Number(dashboard?.total_pages) ||
        Math.max(1, Math.ceil(serverCount / pageSize) || 1)
      setTotalPages(serverPages)
      // Clamped if stored page is past the end after data changes.
      if (currentPage > serverPages) {
        setCurrentPage(serverPages)
      }
      applyDashboardSummary((dashboard?.summary ?? {}) as Record<string, unknown>, setServerSummary)
      logUiResultsLoaded({
        count: rows.length,
        status_summary: summarizeRowStatuses(rows),
      })
    } catch (err) {
      if (token !== refreshTokenRef.current) return
      console.error("Error loading audit dashboard page:", err)
      logUiResultsError({
        error: err instanceof Error ? err.message : "Failed to load audit dashboard",
      })
      setTableRows([])
      setTotalCount(0)
      setTotalPages(1)
    } finally {
      if (token === refreshTokenRef.current) {
        setIsTableLoading(false)
      }
    }
  }, [
    currentPage,
    pageSize,
    debouncedSearch,
    platformFilter,
    analyticsToolFilter,
    statusFilter,
    actionNeededFilter,
    sortColumn,
    sortDirection,
    normalizeAuditType,
  ])

  useEffect(() => {
    loadDashboardPage().catch(() => {})
  }, [loadDashboardPage])

  const refreshDashboard = useCallback(() => {
    loadDashboardPage({ force: true }).catch(() => {})
    if (onProjectRefresh) onProjectRefresh()
  }, [loadDashboardPage, onProjectRefresh])

  // Filter projects based on selected filters
  const getFilteredProjects = () => tableRows

  const compareText = (a: string, b: string) =>
    a.localeCompare(b, undefined, { sensitivity: "base", numeric: true })

  const getSortValue = (project: AuditProjectItem, column: DashboardSortColumn): string | number => {
    if (column === "website") {
      return asString(project.title ? project.title : project.project_name ?? "")
    }
    if (column === "urlCount") {
      const count = Number(project.url_count)
      return Number.isFinite(count) && count >= 0 ? count : -1
    }
    if (column === "detected") {
      return resolveDetectedToolsBaseLabel(
        project,
        detectedAuditTypesByProject[String(project.id)]
      )
    }
    if (column === "selected") {
      return getSelectedToolLabel(project)
    }
    if (column === "scan") {
      return asString(project.latest_scan_type_label || project.latest_scan_type || "")
    }
    if (column === "audited") {
      return asString(project.latest_audited_on || project.updated_at || project.created_at || "")
    }
    if (column === "score") {
      const score = Number(project.latest_health_score)
      return Number.isFinite(score) ? score : -1
    }
    return asString(project.latest_status ?? "")
  }

  // Get paginated projects (already server-paged); apply client sort for non-API columns.
  // If a payload expands past pageSize, slice so the table never shows more than one page.
  const getPaginatedProjects = () => {
    let rows = tableRows
    if (sortColumn && sortColumn !== "audited" && sortColumn !== "score") {
      rows = [...tableRows]
      rows.sort((a, b) => {
        const av = getSortValue(a, sortColumn)
        const bv = getSortValue(b, sortColumn)
        const cmp =
          typeof av === "number" && typeof bv === "number"
            ? av - bv
            : compareText(String(av), String(bv))
        return sortDirection === "asc" ? cmp : -cmp
      })
    }
    if (rows.length > pageSize) {
      const start = (currentPage - 1) * pageSize
      if (start > 0 && start < rows.length) {
        return rows.slice(start, start + pageSize)
      }
      return rows.slice(0, pageSize)
    }
    return rows
  }

  const toggleColumnSort = (column: DashboardSortColumn) => {
    if (sortColumn === column) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setSortColumn(column)
    setSortDirection(column === "website" || column === "detected" || column === "selected" ? "asc" : "desc")
  }

  const clearDashboardFilters = () => {
    setPlatformFilter("all")
    setAnalyticsToolFilter("")
    setStatusFilter("all-status")
    setActionNeededFilter(false)
  }

  const hasActiveFilters =
    platformFilter !== "all" ||
    Boolean(analyticsToolFilter) ||
    statusFilter !== "all-status" ||
    actionNeededFilter

  const renderSortableHead = (
    label: string,
    column: DashboardSortColumn,
    align: "left" | "center" = "left"
  ) => {
    const active = sortColumn === column
    const centered = align === "center"
    return (
      <th className={centered ? auditTableUrlCountHeadClass : auditTableHeadClass}>
        <button
          type="button"
          className={cn(
            "gap-1 whitespace-nowrap text-[14px] font-bold text-black",
            centered
              ? "flex w-full items-center justify-center"
              : "inline-flex items-center text-left"
          )}
          onClick={() => toggleColumnSort(column)}
          title={`Sort by ${label}`}
        >
          <span>{label}</span>
          {!active && (
            <ArrowUpDown
              className={cn("h-3.5 w-3.5 shrink-0 text-gray-400", !centered && "ml-1")}
            />
          )}
          {active && sortDirection === "asc" && (
            <ArrowUp
              className={cn("h-3.5 w-3.5 shrink-0 text-black", !centered && "ml-1")}
            />
          )}
          {active && sortDirection === "desc" && (
            <ArrowDown
              className={cn("h-3.5 w-3.5 shrink-0 text-black", !centered && "ml-1")}
            />
          )}
        </button>
      </th>
    )
  }

  // Extract unique analytics tools for filter
  const FIXED_ANALYTICS_TOOL_FILTERS = [
    "Google Tag Manager",
    "Adobe Experience Platform Web SDK",
    "Adobe Analytics",
    "No analytics",
  ] as const

  const uniqueAnalyticsTools = Array.from(
    new Set(
      [...tableRows, ...projects]
        .map((p: any) => p.project_analytics_tool)
        .filter((tool): tool is string => Boolean(tool))
    )
  )

  const analyticsToolOptions = Array.from(
    new Set<string>([...FIXED_ANALYTICS_TOOL_FILTERS, ...uniqueAnalyticsTools])
  )

  const dashboardStats = useMemo(() => serverSummary, [serverSummary])

  const tableLoading = isLoading || isTableLoading

  /** Shared cell chrome for the audit projects table. Long values wrap; headers stay on one line. */
  const auditTableHeadBaseClass =
    "whitespace-nowrap border-b border-[#E5E7EB] px-3 py-3.5 align-middle text-[14px] font-bold leading-snug text-black"
  const auditTableHeadClass = cn(auditTableHeadBaseClass, "text-left")
  const auditTableUrlCountHeadClass = cn(auditTableHeadBaseClass, "text-center")
  const auditTableCellClass =
    "break-words border-b border-[#E5E7EB] px-3 py-3.5 align-middle text-[14px] leading-snug"
  const auditTableUrlCountCellClass = cn(
    auditTableCellClass,
    "whitespace-nowrap text-center tabular-nums text-[#5F6368]"
  )

  // Helper: check if a given project is currently in progress
  const isProjectInProgress = (project: any): boolean =>
    getResolvedProjectStatus(project) === 'In Progress'

  // Helper: no analytics detected/implemented projects should not be auditable.
  const isNoAnalyticsProject = (project: any): boolean => {
    const tool = asString(project?.project_analytics_tool).toLowerCase()
    return tool.includes("no analytics")
  }

  const inferAuditTypeFromProjectTool = (project: AuditProjectItem): "adobe_launch" | "aep_websdk" | "gtm" => {
    const tool = asString((project as any)?.project_analytics_tool).toLowerCase()
    if (!tool) return "adobe_launch"
    if (tool.includes("google tag manager") || tool === "gtm") return "gtm"
    if (tool.includes("web sdk") || tool.includes("aep")) return "aep_websdk"
    if (tool.includes("adobe analytics") || tool.includes("launch")) return "adobe_launch"
    return "adobe_launch"
  }

  /** Prefer the audit row platform (same as Manual Diagnose), not project tool guess. */
  const resolveResultAuditType = (
    project: AuditProjectItem,
    audit?: { technical_details?: { audit_type?: string; tag_scan_status?: string } | null } | null
  ): "adobe_launch" | "aep_websdk" | "gtm" => {
    return (
      resolveAuditTypeFromTechnicalDetails(audit?.technical_details) ??
      normalizeAuditTypeValue((project as any)?.latest_audit_type) ??
      inferAuditTypeFromProjectTool(project)
    )
  }

  // Handle cancel audit click - show dialog
  // Helper function to handle viewing audit with session ID
  const handleViewAuditWithSessionId = (project: any) => async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const isTerminal = isTerminalDashboardStatus(project.latest_status)
      const auditGroupId = asString(project.audit_group_id) || undefined
      const activePlatform = (project.latest_audit_type || project.latest_audit_types?.[0]) as AuditType | undefined

      // Prefer audits[].id (same shape as project audits API) for website-menu results.
      const fromAuditsList = Array.isArray(project.audits) ? project.audits[0] : null
      let auditId: number | undefined =
        fromAuditsList?.id ??
        (Number.isFinite(Number(project.audit_id)) ? Number(project.audit_id) : undefined) ??
        (Number.isFinite(Number(project.latest_audit_id))
          ? Number(project.latest_audit_id)
          : undefined)
      let fetchedAudit: any = fromAuditsList

      if (!auditId && !auditGroupId && project.latest_audit_session_id) {
        try {
          fetchedAudit = await AuditApiService.getAuditBySessionId(project.latest_audit_session_id);
          auditId = fetchedAudit?.id
        } catch {
          console.log('Could not fetch audit ID, using session ID only');
        }
      }

      navigate(
        buildAuditResultsPageUrl({
          projectId: project.id,
          auditGroupId,
          activePlatform,
          auditSessionId: project.latest_audit_session_id,
          auditId: auditId ?? project.audit_id,
          auditType: auditGroupId ? undefined : resolveResultAuditType(project, fetchedAudit),
          skipLoading: isTerminal,
        })
      );
    } catch (error) {
      console.error('Error opening audit results:', error);
      navigate(
        buildAuditResultsPageUrl({
          projectId: project.id,
          auditSessionId: project.latest_audit_session_id,
          auditType: resolveResultAuditType(project),
        })
      );
    }
  };

  // Helper function to handle viewing audit by fetching from project
  const handleViewAuditByProject = (project: any) => async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      if (project.audit_group_id && project.is_multi_platform) {
        const isTerminal = isTerminalDashboardStatus(project.latest_status)
        navigate(
          buildAuditResultsPageUrl({
            projectId: project.id,
            auditGroupId: project.audit_group_id,
            activePlatform: (project.latest_audit_type || project.latest_audit_types?.[0]) as AuditType | undefined,
            skipLoading: isTerminal,
          })
        )
        return
      }

      const projectAudits = await AuditApiService.getProjectAudits(project.id);
      const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : [];
      if (audits.length > 0 && audits[0].id) {
        const latestAudit = audits[0];
        const auditGroupId = firstString(latestAudit.audit_group_id, latestAudit.technical_details?.audit_group_id) || undefined

        const isTerminal = isTerminalAuditOverallStatus(latestAudit.overall_status)

        navigate(
          buildAuditResultsPageUrl({
            projectId: project.id,
            auditGroupId,
            activePlatform: auditGroupId
              ? (normalizeAuditTypeValue(latestAudit.technical_details?.audit_type) ?? undefined)
              : undefined,
            auditSessionId: latestAudit.audit_session_id,
            auditId: latestAudit.id,
            auditType: auditGroupId ? undefined : resolveResultAuditType(project, latestAudit),
            skipLoading: isTerminal,
          })
        );
      } else {
        toast({
          title: "No audit results",
          description: "No audit results available for this project.",
          variant: "destructive",
        })
      }
    } catch (error) {
      console.error('Error fetching audit:', error);
      toast({
        title: "Failed to load audit results",
        description: "Please try again.",
        variant: "destructive",
      })
    }
  };

  const handleCancelAuditClick = (project: any, e: React.MouseEvent) => {
    e.stopPropagation()
    setProjectToCancel(project)
    setShowCancelDialog(true)
  }


  // Handle dev/test URLs dialog success
  const handleDevTestUrlsSuccess = () => {
    refreshDashboard()
  }


  // Handle cancel dialog close
  const handleCancelDialogClose = () => {
    setShowCancelDialog(false)
    setProjectToCancel(null)
  }

  // Handle cancel audit confirmation — cancel every RUNNING session for the project
  // (covers multi-platform diagnosis groups, not only latest_audit_session_id).
  const collectRunningSessionIds = async (project: AuditProjectItem): Promise<Set<string>> => {
    const sessionIds = new Set<string>()
    if (project.latest_audit_session_id) {
      sessionIds.add(asString(project.latest_audit_session_id))
    }
    if (!project.id) return sessionIds

    try {
      const projectAudits = await AuditApiService.getProjectAudits(project.id)
      const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
      for (const audit of audits) {
        if (isRunningDbStatus(audit?.overall_status) && audit?.audit_session_id) {
          sessionIds.add(asString(audit.audit_session_id))
        }
      }
    } catch (error) {
      console.error("Error fetching project audits for cancel:", error)
    }
    return sessionIds
  }

  const handleCancelAuditConfirm = async () => {
    if (!projectToCancel) {
      setShowCancelDialog(false)
      return
    }

    const project = projectToCancel
    setShowCancelDialog(false)

    const sessionIds = await collectRunningSessionIds(project)
    if (sessionIds.size === 0) {
      toast({
        title: "Cannot cancel diagnosis",
        description: "No running audit session was found. It may have already finished.",
        variant: "destructive",
      })
      setProjectToCancel(null)
      return
    }

    const primarySessionId = project.latest_audit_session_id
      ? asString(project.latest_audit_session_id)
      : Array.from(sessionIds)[0]
    const cancellingKey = project.id != null ? `project:${project.id}` : primarySessionId

    try {
      setCancellingAudit(cancellingKey)
      const results = await Promise.allSettled(
        Array.from(sessionIds).map((id) => AuditApiService.cancelAudit(id))
      )
      const failed = results.filter((r) => r.status === "rejected")
      if (failed.length === results.length) {
        const first = failed[0]
        const reason = first && first.status === "rejected" ? first.reason : undefined
        const errorMessage =
          reason instanceof Error ? reason.message : "Failed to cancel diagnosis"
        toast({
          title: "Failed to cancel diagnosis",
          description: asString(errorMessage),
          variant: "destructive",
        })
        return
      }
      toast({
        title: "Diagnosis cancelled",
        description:
          sessionIds.size > 1
            ? `Stopped ${sessionIds.size} running audit sessions.`
            : "The diagnosis has been stopped.",
      })
      if (onProjectRefresh) {
        onProjectRefresh()
      }
      loadDashboardPage({ force: true }).catch(() => {})
    } catch (error: unknown) {
      const errorMessage =
        error instanceof Error ? error.message : "Failed to cancel diagnosis"
      toast({
        title: "Failed to cancel diagnosis",
        description: asString(errorMessage),
        variant: "destructive",
      })
    } finally {
      setCancellingAudit(null)
      setProjectToCancel(null)
    }
  }

  const handleDeleteScanClick = (project: AuditProjectItem, e: React.MouseEvent) => {
    e.stopPropagation()
    setProjectToDelete(project)
    setShowDeleteDialog(true)
  }

  const handleDeleteDialogClose = () => {
    setShowDeleteDialog(false)
    setProjectToDelete(null)
  }

  const handleDeleteScanConfirm = async () => {
    if (!projectToDelete) {
      setShowDeleteDialog(false)
      return
    }

    const project = projectToDelete
    const auditIds = collectDashboardRowAuditIds(project)
    if (auditIds.length === 0) {
      toast({
        title: "Cannot delete scan",
        description: "No audit record was found for this row.",
        variant: "destructive",
      })
      handleDeleteDialogClose()
      return
    }

    const deleteKey = asString(project.audit_row_id ?? project.id)
    setShowDeleteDialog(false)

    try {
      setDeletingScanKey(deleteKey)
      const results = await Promise.allSettled(
        auditIds.map((auditId) => AuditApiService.deleteAudit(auditId))
      )
      const failed = results.filter((result) => result.status === "rejected")
      if (failed.length === results.length) {
        const first = failed[0]
        const reason = first && first.status === "rejected" ? first.reason : undefined
        toast({
          title: "Failed to delete scan",
          description: reason instanceof Error ? reason.message : "Please try again.",
          variant: "destructive",
        })
        return
      }
      toast({
        title: "Scan deleted",
        description:
          auditIds.length > 1
            ? `Removed ${auditIds.length} platform audits from this run.`
            : "The audit report has been removed.",
      })
      refreshDashboard()
    } catch (error: unknown) {
      toast({
        title: "Failed to delete scan",
        description: error instanceof Error ? error.message : "Please try again.",
        variant: "destructive",
      })
    } finally {
      setDeletingScanKey(null)
      setProjectToDelete(null)
    }
  }

  const handleDownloadProjectReport = async (project: any, format: 'csv' | 'xlsx' | 'pdf' = 'csv') => {
    try {
      // Get project audits
      const projectAudits = await AuditApiService.getProjectAudits(project.id)
      
      if (projectAudits.audits.length === 0) {
        toast({
          title: "No audit data",
          description: "No audit data available for this project.",
          variant: "destructive",
        })
        return
      }

      // Get the latest audit
      const latestAudit = projectAudits.audits[0]
      
      // Get scenarios for the latest audit
      const scenarios = await AuditApiService.getAuditScenarios(latestAudit.id)

      // Transform audit data to unified format
      // Dashboard doesn't have categoryIssues like the results page, so we'll use empty array
      // and getSourceUrlForScenario is simple (just uses audit URL)
      const getSourceUrlForScenario = (scenario: any, index: number) => latestAudit.url ?? '/';
      const categoryIssues: any[] = []; // Dashboard doesn't have category-level issues

      const exportData = transformAuditData(
        latestAudit,
        scenarios,
        categoryIssues,
        getSourceUrlForScenario,
        1, // Single page audit for dashboard
        scenarios.length // Total issues found
      );

      // Generate report based on format
      let blob: Blob;
      if (format === 'csv') {
        blob = generateCSVReport(exportData);
      } else if (format === 'xlsx') {
        blob = await generateXLSXReport(exportData);
      } else {
        // PDF
        blob = await generatePDFReport(exportData);
      }

      // Generate filename
      const filename = generateFilename(latestAudit.url ?? '', format);

      // Download file
      downloadFile(blob, filename);
      
      console.log(`${format.toUpperCase()} report downloaded successfully`);
    } catch (error) {
      console.error(`Error generating ${format.toUpperCase()} report:`, error);
      toast({
        title: `Failed to download ${format.toUpperCase()} report`,
        description: "Please try again.",
        variant: "destructive",
      })
    }
  }

  // Helper function to render health score cell
  const renderHealthScoreCell = (project: any): React.ReactElement => {
    if (project.latest_health_score === undefined || project.latest_health_score === null) {
      return <span className="font-semibold text-[#9AA0A6]">—</span>
    }

    const score = Math.max(0, Math.min(100, Number(project.latest_health_score ?? 0)))
    const scoreAngle = (score / 100) * 180
    const needleAngle = scoreAngle - 180
    const needleRad = (needleAngle * Math.PI) / 180
    const needleLen = 12
    const needleX = 22 + needleLen * Math.cos(needleRad)
    const needleY = 22 + needleLen * Math.sin(needleRad)

    return (
      <div className="flex items-center gap-1.5" title={`${score}%`}>
        <svg width="44" height="28" viewBox="0 0 44 28" className="shrink-0 overflow-visible" aria-hidden>
          <path
            d={getScoreSpeedometerPath(0, 180)}
            fill="none"
            stroke="#E5E7EB"
            strokeWidth="4"
            strokeLinecap="round"
          />
          {score > 0 ? (
            <path
              d={getScoreSpeedometerPath(0, scoreAngle)}
              fill="none"
              stroke={getHealthStrokeColor(score)}
              strokeWidth="4"
              strokeLinecap="round"
            />
          ) : null}
          <line
            x1="22"
            y1="22"
            x2={needleX}
            y2={needleY}
            stroke="#374151"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="22" cy="22" r="2" fill="#374151" />
        </svg>
        <span className={cn("text-[14px] font-semibold tabular-nums", getHealthColor(score))}>
          {score}%
        </span>
      </div>
    )
  }

  // Helper function to render audit result button
  const renderAuditResultButton = (project: any): React.ReactElement | null => {
    const status = getResolvedProjectStatus(project)
    // Failed / Cancelled / Completed rows remain viewable (historical Website Audit Results).
    const hasAudit =
      Boolean(project.latest_audit_session_id) ||
      (status !== "Yet to start" && Boolean(project.id))

    if (!hasAudit) {
      return (
        <div className="flex justify-center">
          <span className="text-sm text-[#9AA0A6]">—</span>
        </div>
      )
    }

    const onClick = project.latest_audit_session_id
      ? handleViewAuditWithSessionId(project)
      : project.id
        ? handleViewAuditByProject(project)
        : undefined

    if (!onClick) return null

    return (
      <div className="flex justify-center">
        <button
          type="button"
          className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#198754] transition-colors hover:bg-[#E9F8EF]"
          title="View Latest Audit Result"
          onClick={onClick}
        >
          <Eye className="h-4 w-4" strokeWidth={1.75} />
        </button>
      </div>
    )
  }


  // Helper function to render dev/test URL row
  const renderUrlRow = (project: any, urlType: 'dev' | 'test'): React.ReactElement | null => {
    const url = urlType === 'dev' ? project.project_dev_url : project.project_qa_url
    if (!url) return null

    const bgColor = urlType === 'dev' ? 'bg-blue-50/30' : 'bg-green-50/30'
    const labelColor = urlType === 'dev' ? 'text-blue-600' : 'text-green-600'
    const label = urlType === 'dev' ? 'Dev:' : 'Test:'

    const noAnalytics = isNoAnalyticsProject(project)
    const detectedTools = getDetectedToolsLabel(project)
    const selectedTool = getSelectedToolLabel(project)
    return (
      <tr
        key={`${project.id}-${urlType}`}
        className={cn(`group border-b border-[#E5E7EB] ${bgColor}`)}
      >
        <td className={cn(auditTableCellClass, "pl-8 font-medium text-[#202124]")}>
          <div className="flex min-w-0 items-start gap-1.5">
            <span className={`shrink-0 text-xs font-semibold ${labelColor}`}>{label}</span>
            <span className="min-w-0 break-all text-sm" title={url}>
              {url}
            </span>
          </div>
        </td>
        <td className={auditTableUrlCountCellClass}>—</td>
        <td className={auditTableCellClass} title={detectedTools}>
          {detectedTools}
        </td>
        <td className={auditTableCellClass} title={selectedTool}>
          {selectedTool}
        </td>
        {/* Temporarily hidden: Platform column
        <td className={auditTableCellClass}>{project.project_platform ?? 'Web'}</td>
        */}
        <td className={auditTableCellClass}>—</td>
        <td className={auditTableCellClass}>—</td>
        <td className={auditTableCellClass}>—</td>
        <td className={auditTableCellClass}>
          <Badge className={cn("px-2.5 py-0.5 text-xs font-medium", getStatusColor("Yet to start"))} variant="secondary">
            Yet to start
          </Badge>
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          <span className="text-sm text-[#9AA0A6]">—</span>
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          {canRunAuditUser ? (
            <button
              type="button"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#E5E7EB] text-[#9AA0A6] transition-colors hover:bg-[#D1D5DB] disabled:cursor-not-allowed disabled:opacity-50"
              onClick={(e) => {
                e.stopPropagation()
                onStartAudit(project.title ?? project.project_name, url, {
                  preferredAuditType:
                    normalizeAuditTypeValue(project.latest_audit_type) ?? undefined,
                })
              }}
              disabled={isProjectInProgress(project) || noAnalytics}
              title={auditButtonTitle(
                noAnalytics,
                isProjectInProgress(project),
                `Start audit for ${label} URL`
              )}
            >
              <Play className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <span className="text-[#9AA0A6]">—</span>
          )}
        </td>
      </tr>
    )
  }

  // Helper function to render project row action buttons
  const renderHealHistoryButton = (project: AuditProjectItem): React.ReactElement | null => {
    const projectId = Number(project.id)
    if (!Number.isFinite(projectId) || projectId <= 0) return null
    return <ProjectHealRollbackHistory projectId={projectId} trigger="icon" />
  }

  const renderDeleteScanButton = (project: AuditProjectItem, status: string): React.ReactElement | null => {
    if (!canDeleteDashboardRow(project, status)) return null

    const deleteKey = asString(project.audit_row_id ?? project.id)
    const isDeleting = deletingScanKey === deleteKey

    return (
      <button
        type="button"
        className={cn(
          "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#6B7280] transition-colors hover:border-[#DC3545]/30 hover:bg-[#FEECEC] hover:text-[#DC3545] disabled:cursor-not-allowed disabled:opacity-50"
        )}
        title="Delete scan"
        disabled={isDeleting}
        onClick={(e) => handleDeleteScanClick(project, e)}
      >
        {isDeleting ? (
          <RefreshCw className="h-3.5 w-3.5 animate-spin" strokeWidth={2.25} />
        ) : (
          <Trash2 className="h-3.5 w-3.5" strokeWidth={2} />
        )}
      </button>
    )
  }

  const renderProjectRowActions = (project: any, options: {
    noAnalytics: boolean
    auditDisabled: boolean
    showCancel: boolean
  }): React.ReactElement => {
    const { noAnalytics, auditDisabled, showCancel } = options
    if (!canRunAuditUser) {
      return (
        <div className="mx-auto inline-flex items-center justify-center gap-1.5">
          {renderHealHistoryButton(project)}
        </div>
      )
    }

    const status = getResolvedProjectStatus(project)
    const startAudit = (e: React.MouseEvent) => {
      e.stopPropagation()
      onStartAudit(project.title ?? project.project_name, project.project_domain_url, {
        preferredAuditType:
          normalizeAuditTypeValue(project.latest_audit_type) ?? undefined,
      })
    }

    const circleBtn =
      "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-50"

    if (showCancel || status === "In Progress") {
      return (
        <div className="mx-auto inline-flex items-center justify-center gap-1.5">
          <button
            type="button"
            className={cn(circleBtn, "bg-[#2196F3] text-white hover:bg-[#1E88E5]")}
            title="In Progress"
            disabled
          >
            <Play className="h-3.5 w-3.5 fill-current" />
          </button>
          <button
            type="button"
            className={cn(circleBtn, "bg-[#DC3545] text-white hover:bg-[#C82333]")}
            title="Cancel diagnosis"
            disabled={cancellingAudit === `project:${project.id}`}
            onClick={(e) => handleCancelAuditClick(project, e)}
          >
            {cancellingAudit === `project:${project.id}` ? (
              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <X className="h-3.5 w-3.5" strokeWidth={2.25} />
            )}
          </button>
          {renderHealHistoryButton(project)}
        </div>
      )
    }

    if (status === "Failed") {
      return (
        <div className="mx-auto inline-flex items-center justify-center gap-1.5">
          <button
            type="button"
            className={cn(circleBtn, "bg-[#DC3545] text-white hover:bg-[#C82333]")}
            title={auditButtonTitle(noAnalytics, false, "Re-audit")}
            disabled={auditDisabled}
            onClick={startAudit}
          >
            <RefreshCw className="h-3.5 w-3.5" strokeWidth={2.25} />
          </button>
          {renderHealHistoryButton(project)}
          {renderDeleteScanButton(project, status)}
        </div>
      )
    }

    if (status === "Completed") {
      return (
        <div className="mx-auto inline-flex items-center justify-center gap-1.5">
          <button
            type="button"
            className={cn(circleBtn, "bg-[#198754] text-white hover:bg-[#157347]")}
            title={auditButtonTitle(noAnalytics, false, "Start Audit")}
            disabled={auditDisabled}
            onClick={startAudit}
          >
            <Play className="h-3.5 w-3.5 fill-current" />
          </button>
          {renderHealHistoryButton(project)}
          {renderDeleteScanButton(project, status)}
        </div>
      )
    }

    // Yet to start / Cancelled / other — muted play (matches Website Audit Results mock)
    if (status === "Cancelled" || status === "Yet to start") {
      return (
        <div className="mx-auto inline-flex items-center justify-center gap-1.5">
          <button
            type="button"
            className={cn(circleBtn, "bg-[#E5E7EB] text-[#9AA0A6] hover:bg-[#D1D5DB]")}
            title={auditButtonTitle(noAnalytics, false, "Not Started / Cancelled")}
            disabled={auditDisabled}
            onClick={startAudit}
          >
            <Play className="h-3.5 w-3.5 fill-current" />
          </button>
          {status === "Cancelled" ? renderDeleteScanButton(project, status) : null}
          {renderHealHistoryButton(project)}
        </div>
      )
    }

    return (
      <div className="mx-auto inline-flex items-center justify-center gap-1.5">
        <button
          type="button"
          className={cn(circleBtn, "bg-[#198754] text-white hover:bg-[#157347]")}
          title={auditButtonTitle(noAnalytics, false, "Start Audit")}
          disabled={auditDisabled}
          onClick={startAudit}
        >
          <Play className="h-3.5 w-3.5 fill-current" />
        </button>
        {renderHealHistoryButton(project)}
        {renderDeleteScanButton(project, status)}
      </div>
    )
  }

  // Helper function to render main project row
  const renderProjectRow = (project: any, rowIndex = 0): React.ReactElement => {
    const noAnalytics = isNoAnalyticsProject(project)
    const auditDisabled = isProjectInProgress(project) || noAnalytics
    const projectStatus = getResolvedProjectStatus(project)
    const showCancel =
      projectStatus === "In Progress" || isRunningDbStatus(project.latest_status)
    const websiteName = project.title ?? project.project_name ?? ""
    const websiteUrl = asString(project.website_url ?? project.project_domain_url)
    const websiteHost = websiteUrl ? extractDomain(websiteUrl) : ""
    const urlCount =
      typeof project.url_count === "number" && Number.isFinite(project.url_count)
        ? project.url_count
        : null
    const detectedTools = getDetectedToolsLabel(project)
    const selectedTool = getSelectedToolLabel(project)
    const detectedTypeKeys = extractNormalizedTypeKeys(
      project?.latest_audit_types ?? detectedAuditTypesByProject[asString(project?.id)] ?? []
    )
    const selectedTypeKeys = getSelectedTypeKeys(project)
    const scanTypeLabel = project.latest_scan_type_label ?? "—"
    const zebraBg = rowIndex % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
    return (
      <tr
        key={project.audit_row_id ?? `${project.id ?? "project"}-${project.latest_audit_session_id || project.created_date || project.title}`}
        className={cn("group transition-colors hover:bg-[#F3F4F6]", zebraBg)}
      >
        <td className={cn(auditTableCellClass, "font-medium text-[#202124]")}>
          <div className="min-w-0">
            <div className="truncate" title={websiteName}>
              {websiteName}
            </div>
            {websiteHost ? (
              <a
                href={websiteUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="truncate text-xs font-normal text-blue-600 underline hover:text-blue-800"
                title={websiteUrl}
              >
                {websiteHost}
              </a>
            ) : null}
          </div>
        </td>
        <td className={auditTableUrlCountCellClass}>
          {urlCount == null ? "—" : urlCount}
        </td>
        <td className={cn(auditTableCellClass)} title={detectedTools}>
          {detectedTypeKeys.length > 0 ? (
            <div className="flex items-center gap-1.5">
              {detectedTypeKeys.map((t) => (
                <AuditPlatformIcon key={t} platform={t} size="sm" />
              ))}
            </div>
          ) : (
            <span className="text-[#5F6368]">{detectedTools}</span>
          )}
        </td>
        <td className={cn(auditTableCellClass)} title={selectedTool}>
          {selectedTypeKeys.length > 0 ? (
            <div className="flex items-center gap-1.5">
              {selectedTypeKeys.map((t) => (
                <AuditPlatformIcon key={t} platform={t} size="sm" />
              ))}
            </div>
          ) : (
            <span className="text-[#5F6368]">{selectedTool}</span>
          )}
        </td>
        <td className={cn(auditTableCellClass, "whitespace-nowrap text-[#5F6368]")} title={scanTypeLabel}>
          {scanTypeLabel}
        </td>
        <td className={cn(auditTableCellClass, "whitespace-nowrap text-[#5F6368]")}>
          {project.created_date ? formatDate(project.created_date) || "N/A" : "N/A"}
        </td>
        <td className={cn(auditTableCellClass, "whitespace-nowrap")}>
          {renderHealthScoreCell(project)}
        </td>
        <td className={cn(auditTableCellClass, "whitespace-nowrap")}>
          <Badge className={cn("px-2.5 py-0.5 text-xs font-medium", getStatusColor(projectStatus))} variant="secondary">
            {projectStatus}
          </Badge>
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          {renderAuditResultButton(project)}
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          {renderProjectRowActions(project, { noAnalytics, auditDisabled, showCancel })}
        </td>
      </tr>
    )
  }

  return (
    <div className="max-w-full flex-1 space-y-6 bg-white p-4 pt-6 md:p-8">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
          Sites & findings
        </h2>
        <p className="mt-2 max-w-[660px] text-[14.5px] text-[#6C757D]">
          Review audited sites, scan status, and findings that still need action.
        </p>
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-lg border border-[#E5E7EB] bg-white p-5 text-left transition-all hover:shadow-sm",
            statusFilter === "completed" && !actionNeededFilter && "ring-2 ring-[#198754]"
          )}
          onClick={() => {
            if (statusFilter === "completed" && !actionNeededFilter) {
              setStatusFilter("all-status")
            } else {
              setStatusFilter("completed")
              setActionNeededFilter(false)
            }
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Audit Completed</span>
            <CheckCircle className="h-6 w-6 text-[#198754]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isLoading}
            value={dashboardStats.completed}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#198754]">
            {dashboardStats.completedThisMonth > 0
              ? `+${dashboardStats.completedThisMonth} this month`
              : "this month"}
          </p>
        </button>

        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-lg border border-[#E5E7EB] bg-white p-5 text-left transition-all hover:shadow-sm",
            statusFilter === "yet-to-start" && !actionNeededFilter && "ring-2 ring-[#4F7FFF]"
          )}
          onClick={() => {
            if (statusFilter === "yet-to-start" && !actionNeededFilter) {
              setStatusFilter("all-status")
            } else {
              setStatusFilter("yet-to-start")
              setActionNeededFilter(false)
            }
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Audit Yet to Start</span>
            <Clock className="h-6 w-6 text-[#4F7FFF]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isLoading}
            value={dashboardStats.yetToStart}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#5F6368]">in queue</p>
        </button>

        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-lg border border-[#E5E7EB] bg-white p-5 text-left transition-all hover:shadow-sm",
            statusFilter === "cancelled" && !actionNeededFilter && "ring-2 ring-orange-500"
          )}
          onClick={() => {
            if (statusFilter === "cancelled" && !actionNeededFilter) {
              setStatusFilter("all-status")
            } else {
              setStatusFilter("cancelled")
              setActionNeededFilter(false)
            }
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Audit Cancelled</span>
            <XCircle className="h-6 w-6 text-[#6B7280]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isLoading}
            value={dashboardStats.cancelled}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#5F6368]">
            {dashboardStats.cancelledThisQuarter > 0
              ? `${dashboardStats.cancelledThisQuarter} this quarter`
              : "this quarter"}
          </p>
        </button>

        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-lg border border-[#E5E7EB] bg-white p-5 text-left transition-all hover:shadow-sm",
            actionNeededFilter && "ring-2 ring-[#DC3545]"
          )}
          onClick={() => {
            setActionNeededFilter(!actionNeededFilter)
            setStatusFilter("all-status")
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Audit Action Needed</span>
            <AlertTriangle className="h-6 w-6 text-[#F59E0B]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isLoading}
            value={dashboardStats.actionNeeded}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#DC3545]">needs review</p>
        </button>

        {/* Audit Score - Commented out for future reuse */}
        {/* <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-purple-100 rounded-lg">
                <TrendingUp className="h-6 w-6 text-purple-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Audit Score</p>
                <p className="text-2xl font-bold text-gray-900">
                  {loadingSummary ? "..." : `${Math.round(summary?.average_health_score ?? 0)}%`}
                </p>
              </div>
            </div>
          </CardContent>
        </Card> */}
      </div>

      {/* Audit Insights - Commented out for future reuse */}
      {/* <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Top Issues</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {loadingSummary ? (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">Loading...</span>
                </li>
              ) : summary?.most_common_issues?.slice(0, 3).map((issue: string, index: number) => (
                <li key={index} className="flex items-start gap-2">
                  <span className="text-red-500 mt-1">•</span>
                  <span className="text-sm text-gray-700">{issue}</span>
                </li>
              )) || (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">No issues found</span>
                </li>
              )}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Quick Fix Recommendations</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {loadingSummary ? (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">Loading...</span>
                </li>
              ) : summary?.recent_audits?.[0]?.recommendations?.slice(0, 3).map((rec: string, index: number) => (
                <li key={index} className="flex items-start gap-2">
                  <span className="text-green-500 mt-1">✓</span>
                  <span className="text-sm text-gray-700">{rec}</span>
                </li>
              )) || (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">No recommendations available</span>
                </li>
              )}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Recent Improvements</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <div>
                <div className="flex justify-between text-sm mb-1">
                  <span className="text-gray-600">Last Audit</span>
                  <span className="font-semibold">78%</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-gray-600">Current Audit</span>
                  <span className="font-semibold text-green-600">82%</span>
                </div>
              </div>
              <div className="pt-2 border-t">
                <p className="text-sm text-green-600 font-medium">+4% improvement</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div> */}

      {/* Projects Table */}
      <div className="space-y-4">
        <div className="relative z-20">
          <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
            <h3 className="text-base font-semibold text-[#202124]">Website Audit Results</h3>
            <div className="relative flex w-full items-center gap-2 sm:w-auto">
              <div className="relative min-w-[200px] flex-1 sm:w-[280px] sm:flex-none">
                <Search
                  className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                  strokeWidth={1.5}
                />
                <Input
                  type="search"
                  placeholder="Search projects..."
                  className="h-10 w-full rounded-md border-[#E5E7EB] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                />
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setFiltersOpen((open) => !open)}
                className={cn(
                  "h-10 shrink-0 gap-2 rounded-md border-[#E5E7EB] bg-white px-3 text-sm font-medium text-[#374151] shadow-none hover:bg-[#F9FAFB]",
                  filtersOpen && "border-[#198754]/40 bg-[#F7FBF9] text-[#198754]"
                )}
              >
                <Filter className="h-4 w-4" strokeWidth={1.5} />
                Filter
                {hasActiveFilters ? (
                  <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-[#198754] px-1.5 text-[10px] font-semibold text-white">
                    !
                  </span>
                ) : null}
                {filtersOpen ? (
                  <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                ) : (
                  <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
                )}
              </Button>

              {filtersOpen ? (
                <div className="absolute right-0 top-[calc(100%+8px)] z-30 w-[min(100vw-2rem,560px)] rounded-md border border-[#E5E7EB] bg-white p-4 shadow-lg">
                  <div className="mb-4 flex items-center justify-between gap-3">
                    <button
                      type="button"
                      onClick={clearDashboardFilters}
                      disabled={!hasActiveFilters}
                      className="inline-flex items-center gap-1.5 text-sm font-medium text-[#9AA0A6] transition-colors hover:text-[#5F6368] disabled:opacity-40"
                    >
                      <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} />
                      Clear Filters
                    </button>
                    <button
                      type="button"
                      onClick={() => setFiltersOpen(false)}
                      className="rounded-md p-1 text-[#9AA0A6] hover:bg-[#F3F4F6] hover:text-[#5F6368]"
                      aria-label="Collapse filters"
                    >
                      <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                    </button>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 sm:gap-0">
                    <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:pr-4">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Platform
                      </p>
                      {[
                        { value: "all", label: "All" },
                        { value: "web", label: "Web" },
                        { value: "mobile", label: "Mobile" },
                      ].map((option) => (
                        <label
                          key={option.value}
                          className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                        >
                          <Checkbox
                            checked={platformFilter === option.value}
                            onCheckedChange={() => setPlatformFilter(option.value)}
                            className="rounded-md"
                          />
                          {option.label}
                        </label>
                      ))}
                    </div>

                    <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:px-4">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Analytics Tool
                      </p>
                      <div className="max-h-40 space-y-3 overflow-y-auto pr-1">
                        <label className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]">
                          <Checkbox
                            checked={analyticsToolFilter === ""}
                            onCheckedChange={() => setAnalyticsToolFilter("")}
                            className="rounded-md"
                          />
                          All
                        </label>
                        {analyticsToolOptions.map((tool) => (
                          <label
                            key={tool}
                            className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                          >
                            <Checkbox
                              checked={analyticsToolFilter === tool}
                              onCheckedChange={() => setAnalyticsToolFilter(tool)}
                              className="rounded-md"
                            />
                            {displayAnalyticsToolLabel(tool)}
                          </label>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-3 sm:pl-4">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Status
                      </p>
                      {[
                        { value: "all-status", label: "All", actionNeeded: false },
                        { value: "completed", label: "Completed", actionNeeded: false },
                        { value: "yet-to-start", label: "Yet to start", actionNeeded: false },
                        { value: "cancelled", label: "Cancelled", actionNeeded: false },
                        { value: "action-needed", label: "Action needed", actionNeeded: true },
                      ].map((option) => {
                        const checked = option.actionNeeded
                          ? actionNeededFilter
                          : !actionNeededFilter && statusFilter === option.value
                        return (
                          <label
                            key={option.value}
                            className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                          >
                            <Checkbox
                              checked={checked}
                              onCheckedChange={() => {
                                if (option.actionNeeded) {
                                  setActionNeededFilter(true)
                                  setStatusFilter("all-status")
                                } else {
                                  setActionNeededFilter(false)
                                  setStatusFilter(option.value)
                                }
                              }}
                              className="rounded-md"
                            />
                            {option.label}
                          </label>
                        )
                      })}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>
        <div className="relative z-0 w-full overflow-hidden rounded-lg border border-[#E5E7EB] bg-white">
          <table className="audit-dashboard-table w-full table-fixed border-collapse [&_td:nth-child(2)]:text-center [&_th:nth-child(2)]:text-center [&_th:nth-child(2)_button]:flex [&_th:nth-child(2)_button]:w-full [&_th:nth-child(2)_button]:justify-center">
            <colgroup>
              <col className="w-[14%]" />
              <col className="w-[9%]" />
              <col className="w-[14%]" />
              <col className="w-[12%]" />
              <col className="w-[8%]" />
              <col className="w-[9%]" />
              <col className="w-[10%]" />
              <col className="w-[10%]" />
              <col className="w-[6%]" />
              <col className="w-[8%]" />
            </colgroup>
            <thead>
              <tr className="bg-[#F3F4F6]">
                {renderSortableHead("Website Name", "website")}
                {renderSortableHead("URL Count", "urlCount", "center")}
                {renderSortableHead("Detected Tools", "detected")}
                {renderSortableHead("Selected Tool", "selected")}
                {renderSortableHead("Scan Type", "scan")}
                {renderSortableHead("Audited On", "audited")}
                {renderSortableHead("Overall Score", "score")}
                {renderSortableHead("Audit Status", "status")}
                <th className={cn(auditTableHeadClass, "text-center")}>Result</th>
                <th className={cn(auditTableHeadClass, "text-center")}>
                  <span className="inline-flex items-center justify-center gap-1">
                    Actions
                    <TooltipProvider delayDuration={200}>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <button
                            type="button"
                            className="inline-flex h-4 w-4 items-center justify-center rounded-full text-[#9AA0A6] hover:text-[#5F6368] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/20"
                            aria-label="Action button meanings"
                          >
                            <CircleHelp className="h-3.5 w-3.5" strokeWidth={2} />
                          </button>
                        </TooltipTrigger>
                        <TooltipContent
                          side="top"
                          align="end"
                          className="max-w-none space-y-1.5 px-3 py-2.5"
                        >
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#198754] text-white">
                              <Play className="h-2.5 w-2.5 fill-current" />
                            </span>
                            Start Audit
                          </div>
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#2196F3] text-white">
                              <Play className="h-2.5 w-2.5 fill-current" />
                            </span>
                            In Progress
                          </div>
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#DC3545] text-white">
                              <RefreshCw className="h-2.5 w-2.5" strokeWidth={2.5} />
                            </span>
                            Re-audit
                          </div>
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#E5E7EB] text-[#9AA0A6]">
                              <Play className="h-2.5 w-2.5 fill-current" />
                            </span>
                            Not Started / Cancelled
                          </div>
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#6B7280]">
                              <Trash2 className="h-2.5 w-2.5" strokeWidth={2} />
                            </span>
                            Delete scan
                          </div>
                          <div className="flex items-center gap-2 text-xs">
                            <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[#E5E7EB] bg-white text-[#6B7280]">
                              <History className="h-2.5 w-2.5" strokeWidth={2} />
                            </span>
                            Heal and Rollback History
                          </div>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              {(() => {
                const filteredProjects = getFilteredProjects()
                const paginatedProjects = getPaginatedProjects()
                if (tableLoading) {
                  return (
                    <tr className="bg-white">
                      <td
                        colSpan={10}
                        className="border-b border-[#E5E7EB] py-8 text-center align-middle text-muted-foreground"
                      >
                        Loading projects...
                      </td>
                    </tr>
                  )
                }
                if (filteredProjects.length === 0) {
                  return (
                    <tr className="bg-white">
                      <td
                        colSpan={10}
                        className="border-b border-[#E5E7EB] py-8 text-center align-middle"
                      >
                        <div className="flex flex-col items-center gap-2">
                          <Search className="h-8 w-8 text-gray-400" />
                          <p className="text-gray-500">No projects found</p>
                        </div>
                      </td>
                    </tr>
                  )
                }
                return paginatedProjects.flatMap((project: any, index: number) => {
                    const rows = [renderProjectRow(project, index)]
                    
                    if (expandedProjects.has(project.id)) {
                      const devRow = renderUrlRow(project, 'dev')
                      if (devRow) rows.push(devRow)
                      
                      const testRow = renderUrlRow(project, 'test')
                      if (testRow) rows.push(testRow)
                    }
                    
                    return rows
                  })
              })()}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls — keep directly under the table; one row per project. */}
        {(totalCount > 0 || tableRows.length > 0) && (
          <ProjectPagination
            currentPage={currentPage}
            totalPages={totalPages}
            totalCount={totalCount}
            pageSize={pageSize}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            onPageChange={setCurrentPage}
            onPageSizeChange={(newSize) => {
              setPageSize(newSize)
              setCurrentPage(1)
            }}
          />
        )}
      </div>
      
      {/* Cancel Confirmation Dialog */}
      <AlertDialog open={showCancelDialog} onOpenChange={setShowCancelDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Cancel Diagnosis</AlertDialogTitle>
            <AlertDialogDescription>
              Are you sure you want to stop the diagnosis for{" "}
              {projectToCancel
                ? projectToCancel.title || projectToCancel.project_name
                : "this project"}
              ? Any in-progress platform audits for this project will be cancelled and progress will be lost.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancelDialogClose}>
              Keep running
            </AlertDialogCancel>
            <AlertDialogAction 
              onClick={handleCancelAuditConfirm}
              className="bg-red-600 hover:bg-red-700"
            >
              Cancel Diagnosis
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={showDeleteDialog} onOpenChange={setShowDeleteDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete scan</AlertDialogTitle>
            <AlertDialogDescription>
              {(() => {
                const name =
                  projectToDelete?.title ?? projectToDelete?.project_name ?? "this website"
                const count = projectToDelete
                  ? collectDashboardRowAuditIds(projectToDelete).length
                  : 0
                if (count > 1) {
                  return `Remove this scan for ${name}? This deletes ${count} platform audit records and cannot be undone.`
                }
                return `Remove this scan for ${name}? The audit report will be permanently deleted.`
              })()}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleDeleteDialogClose}>Keep scan</AlertDialogCancel>
            <AlertDialogAction
              onClick={handleDeleteScanConfirm}
              className="bg-red-600 hover:bg-red-700"
            >
              Delete scan
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Add/Edit Dev & Test URLs Dialog */}
      {projectForUrls && (
        <AddDevTestUrlsDialog
          open={showDevTestUrlsDialog}
          onClose={() => {
            setShowDevTestUrlsDialog(false)
            setProjectForUrls(null)
          }}
          onSuccess={handleDevTestUrlsSuccess}
          projectId={projectForUrls.id}
          projectName={projectForUrls.title ?? projectForUrls.project_name ?? ''}
          currentDevUrl={projectForUrls.project_dev_url}
          currentTestUrl={projectForUrls.project_qa_url}
        />
      )}
    </div>
  )
}

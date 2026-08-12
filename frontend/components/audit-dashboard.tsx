"use client"

import { useState, useEffect, useMemo, useCallback, useRef } from "react"
import { useNavigate } from "react-router-dom"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown, X, Eye, Filter, ArrowDownWideNarrow, FileSearch } from "lucide-react"
import { formatRegionalDate, formatRegionalTime } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubTrigger,
  DropdownMenuSubContent,
} from "@/components/ui/dropdown-menu"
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
import { buildAuditDashboardRows } from "@/lib/audit-dashboard-rows"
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
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"
import { asString, firstString } from "@/lib/as-string"

/** Project list item shape used by audit dashboard (includes latest_status, latest_health_score from API). */
interface AuditProjectItem {
  id: number
  title?: string
  project_name?: string
  latest_status?: string
  latest_health_score?: number
  latest_audit_session_id?: string
  project_dev_url?: string
  project_qa_url?: string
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

function resolveDashboardSort(healthSort: string, sortOrder: string): string {
  if (healthSort === "asc") return "health_asc"
  if (healthSort === "desc") return "health_desc"
  if (sortOrder === "oldest") return "oldest"
  return "newest"
}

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
  // Approval gate: viewers observe everything read-only — no run/schedule/cancel.
  const isViewerUser = isViewerRole(getStoredUserRole())
  const [platformFilter, setPlatformFilter] = useState<string>("all")
  const [analyticsToolFilter, setAnalyticsToolFilter] = useState<string>("")
  const [statusFilter, setStatusFilter] = useState<string>("all-status")
  const [actionNeededFilter, setActionNeededFilter] = useState<boolean>(false)
  const [healthSort, setHealthSort] = useState<"none" | "asc" | "desc">("none")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("")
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
  const [showDevTestUrlsDialog, setShowDevTestUrlsDialog] = useState<boolean>(false)
  const [projectForUrls, setProjectForUrls] = useState<AuditProjectItem | null>(null)
  const [expandedProjects, setExpandedProjects] = useState<Set<number>>(new Set())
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
    if (score >= 80) return "text-green-600"
    if (score >= 60) return "text-yellow-600"
    return "text-red-600"
  }

  const getHealthBadge = (score: number) => {
    if (score >= 80) return "Good"
    if (score >= 60) return "Moderate"
    return "Poor"
  }

  const getStatusColor = (status: string) => {
    // Handle all status values including In Progress
    if (status === "Completed") return "bg-green-100 text-green-700 hover:!bg-green-100"
    if (status === "In Progress") return "bg-blue-100 text-blue-700 hover:!bg-blue-100"
    if (status === "Cancelled") return "bg-orange-100 text-orange-700 hover:!bg-orange-100"
    if (status === "Failed") return "bg-red-100 text-red-700 hover:!bg-red-100"
    if (status === "Yet to start") return "bg-gray-100 text-gray-700 hover:!bg-gray-100"
    return "bg-gray-100 text-gray-700 hover:!bg-gray-100" // Default fallback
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
  }, [debouncedSearch, platformFilter, analyticsToolFilter, statusFilter, actionNeededFilter, healthSort, sortOrder, pageSize])

  const normalizeAuditType = useCallback((value: unknown): AuditType | "" => {
    return normalizeAuditTypeValue(value) as AuditType | ""
  }, [])

  const loadDashboardPage = useCallback(async (options?: { force?: boolean }) => {
    const token = ++refreshTokenRef.current
    const force = Boolean(options?.force)
    setIsTableLoading(true)
    try {
      const persistedAuditTypeBySession = readPersistedAuditTypeBySession()
      const sort = resolveDashboardSort(healthSort, sortOrder)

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
            per_project_limit: 1,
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
    healthSort,
    sortOrder,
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

  // Get paginated projects (already server-paged)
  const getPaginatedProjects = () => tableRows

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

  const auditActionButtonClass =
    "border-primary/30 text-primary hover:bg-primary/5 hover:text-primary disabled:opacity-50"

  /** Shared cell chrome for the audit projects table (fits container, no horizontal scroll). */
  const auditTableHeadClass =
    "dashboard-table-head overflow-hidden text-ellipsis whitespace-nowrap px-3 py-3.5 text-left align-middle font-semibold"
  const auditTableCellClass = "overflow-hidden px-3 py-3.5 align-middle"
  const auditTableEllipsisClass = "overflow-hidden text-ellipsis whitespace-nowrap"

  // Reset health sort when general sort is applied and vice versa
  useEffect(() => {
    if (sortOrder && healthSort !== "none") {
      setHealthSort("none")
    }
  }, [sortOrder])
  
  useEffect(() => {
    if (healthSort !== "none" && sortOrder) {
      setSortOrder("")
    }
  }, [healthSort])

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

  const handleOpenTrends = (project: any) => (e: React.MouseEvent) => {
    e.stopPropagation()
    if (!project?.id) return
    navigate(`/audit-trends/${project.id}`)
  }

  // Handle cancel audit click - show dialog
  // Helper function to handle viewing audit with session ID
  const handleViewAuditWithSessionId = (project: any) => async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const isTerminal = isTerminalDashboardStatus(project.latest_status)
      const auditGroupId = asString(project.audit_group_id) || undefined
      const activePlatform = (project.latest_audit_type || project.latest_audit_types?.[0]) as AuditType | undefined

      let auditId: number | undefined
      let fetchedAudit: any = null
      if (!auditGroupId && project.latest_audit_session_id) {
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
      if (audits.length > 0 && audits[0].audit_session_id) {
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

  // Handle add/edit dev/test URLs click
  const handleAddDevTestUrlsClick = (project: any, e: React.MouseEvent) => {
    e.stopPropagation()
    setProjectForUrls(project)
    setShowDevTestUrlsDialog(true)
  }

  // Handle dev/test URLs dialog success
  const handleDevTestUrlsSuccess = () => {
    refreshDashboard()
  }

  // Toggle project expansion
  const toggleProjectExpansion = (projectId: number, e: React.MouseEvent) => {
    e.stopPropagation()
    setExpandedProjects(prev => {
      const newSet = new Set(prev)
      if (newSet.has(projectId)) {
        newSet.delete(projectId)
      } else {
        newSet.add(projectId)
      }
      return newSet
    })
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
        blob = generateXLSXReport(exportData);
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
      return (
        <span className="font-semibold text-gray-500">--</span>
      )
    }
    
    const score = Number(project.latest_health_score ?? 0)
    return (
      <span className={`font-semibold ${getHealthColor(score)}`}>
        {getHealthBadge(score)} ({score}%)
      </span>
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
          <span className="text-sm text-muted-foreground">--</span>
        </div>
      )
    }

    if (project.latest_audit_session_id) {
      return (
        <div className="flex justify-center">
          <Button 
            variant="ghost" 
            size="sm" 
            className="text-primary h-8 w-8 p-0" 
            title="View Latest Audit Result"
            onClick={handleViewAuditWithSessionId(project)}
          >
            <Eye className="h-4 w-4" />
          </Button>
        </div>
      )
    }

    if (project.id) {
      return (
        <div className="flex justify-center">
          <Button 
            variant="ghost" 
            size="sm" 
            className="text-primary h-8 w-8 p-0" 
            title="View Latest Audit Result"
            onClick={handleViewAuditByProject(project)}
          >
            <Eye className="h-4 w-4" />
          </Button>
        </div>
      )
    }

    return null
  }

  // Helper function to render download dropdown menu
  const renderDownloadDropdown = (project: any, isDisabled: boolean = false): React.ReactElement => {
    const noAnalytics = isNoAnalyticsProject(project)
    const disabled = isDisabled || noAnalytics
    const disabledTitle = noAnalytics
      ? 'No analytics implementation detected for this site'
      : 'No audit data available to download'

    return (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button 
            size="sm" 
            variant="outline"
            className={`h-[32px] w-[40px] p-0 justify-center ${
              disabled 
                ? 'opacity-50 cursor-not-allowed' 
                : 'hover:bg-gray-50'
            }`}
            disabled={disabled}
            title={disabled ? disabledTitle : 'Download'}
          >
            <FileDown className="h-4 w-4" />
            <span className="sr-only">Download</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem 
            onClick={() => handleDownloadProjectReport(project, 'csv')}
            disabled={disabled}
          >
            <FileDown className="mr-2 h-4 w-4" />
            Download as CSV
          </DropdownMenuItem>
          <DropdownMenuItem 
            onClick={() => handleDownloadProjectReport(project, 'xlsx')}
            disabled={disabled}
          >
            <FileDown className="mr-2 h-4 w-4" />
            Download as Excel
          </DropdownMenuItem>
          <DropdownMenuItem 
            onClick={() => handleDownloadProjectReport(project, 'pdf')}
            disabled={disabled}
          >
            <FileDown className="mr-2 h-4 w-4" />
            Download as PDF
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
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
        className={`group h-12 ${bgColor}`}
      >
        <td className={cn(auditTableCellClass, "pl-8 font-medium")}>
          <div className="flex min-w-0 items-center gap-1.5">
            <span className={`shrink-0 text-xs font-semibold ${labelColor}`}>{label}</span>
            <span className={cn("min-w-0 text-sm", auditTableEllipsisClass)} title={url}>
              {url}
            </span>
          </div>
        </td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)} title={detectedTools}>
          {detectedTools}
        </td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)} title={selectedTool}>
          {selectedTool}
        </td>
        {/* Temporarily hidden: Platform column
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>{project.project_platform ?? 'Web'}</td>
        */}
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>--</td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>--</td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>--</td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>
          <Badge variant="secondary" className="bg-gray-100 text-gray-700">Yet to start</Badge>
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          <span className="text-sm text-muted-foreground">--</span>
        </td>
        <td className={cn(auditTableCellClass, "text-center")}>
          <div className="flex justify-center gap-2">
            <Button
              size="sm"
              variant="outline"
              className="w-[95px] justify-center"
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
              <RefreshCw className="mr-1 h-4 w-4" />
              Audit
            </Button>
          </div>
        </td>
      </tr>
    )
  }

  // Helper function to render project row action buttons
  const renderProjectRowActions = (project: any, options: {
    noAnalytics: boolean
    auditDisabled: boolean
    showCancel: boolean
  }): React.ReactElement => {
    const { noAnalytics, auditDisabled, showCancel } = options
    if (isViewerUser) {
      return <span className="block text-center text-gray-400">—</span>
    }
    return (
      <div
        className={cn(
          "mx-auto inline-flex w-max max-w-full flex-nowrap items-center justify-center",
          showCancel ? "gap-1" : "gap-1.5"
        )}
      >
        <Button
          size={showCancel ? "icon-sm" : "sm"}
          variant="outline"
          className={cn(
            auditActionButtonClass,
            !showCancel && "w-[95px] shrink-0 justify-center",
            showCancel && "shrink-0 gap-0"
          )}
          onClick={(e) => {
            e.stopPropagation()
            onStartAudit(project.title ?? project.project_name, project.project_domain_url, {
              preferredAuditType:
                normalizeAuditTypeValue(project.latest_audit_type) ?? undefined,
            })
          }}
          disabled={auditDisabled}
          title={auditButtonTitle(
            noAnalytics,
            isProjectInProgress(project),
            "Audit"
          )}
        >
          <FileSearch className={cn("h-4 w-4", !showCancel && "mr-1")} aria-hidden />
          {!showCancel ? "Audit" : <span className="sr-only">Audit</span>}
        </Button>
        {showCancel ? (
          <Button
            size="xsmall"
            variant="destructive"
            className="shrink-0 justify-center gap-1 whitespace-nowrap px-2.5"
            onClick={(e) => handleCancelAuditClick(project, e)}
            disabled={cancellingAudit === `project:${project.id}`}
            title="Cancel diagnosis"
          >
            {cancellingAudit === `project:${project.id}` ? (
              <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden />
            ) : (
              <X className="h-3.5 w-3.5" aria-hidden />
            )}
            Cancel
          </Button>
        ) : null}
      </div>
    )
  }

  // Helper function to render main project row
  const renderProjectRow = (project: any): React.ReactElement => {
    const noAnalytics = isNoAnalyticsProject(project)
    const auditDisabled = isProjectInProgress(project) || noAnalytics
    const projectStatus = getResolvedProjectStatus(project)
    const showCancel =
      projectStatus === "In Progress" || isRunningDbStatus(project.latest_status)
    const websiteName = project.title ?? project.project_name ?? ""
    const detectedTools = getDetectedToolsLabel(project)
    const selectedTool = getSelectedToolLabel(project)
    const scanTypeLabel = project.latest_scan_type_label ?? "—"
    return (
      <tr
        key={project.audit_row_id ?? `${project.id ?? "project"}-${project.latest_audit_session_id || project.created_date || project.title}`}
        className="group h-12 hover:bg-[#F8F9FA]"
      >
        <td
          className={cn(auditTableCellClass, "font-medium text-[#202124]", auditTableEllipsisClass)}
          title={websiteName}
        >
          {websiteName}
        </td>
        <td
          className={cn(auditTableCellClass, "text-[13px] text-[#5F6368]", auditTableEllipsisClass)}
          title={detectedTools}
        >
          {detectedTools}
        </td>
        <td
          className={cn(auditTableCellClass, "text-[13px] text-[#5F6368]", auditTableEllipsisClass)}
          title={selectedTool}
        >
          {selectedTool}
        </td>
        <td
          className={cn(auditTableCellClass, "text-[13px] text-[#5F6368]", auditTableEllipsisClass)}
          title={scanTypeLabel}
        >
          {scanTypeLabel}
        </td>
        <td className={cn(auditTableCellClass, "text-[13px] text-[#5F6368]", auditTableEllipsisClass)}>
          {project.created_date ? formatDate(project.created_date) || "N/A" : "N/A"}
        </td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>
          {renderHealthScoreCell(project)}
        </td>
        <td className={cn(auditTableCellClass, auditTableEllipsisClass)}>
          <Badge className={`${getStatusColor(projectStatus)} whitespace-nowrap`} variant="secondary">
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
    <div className="flex-1 space-y-6 overflow-x-hidden p-4 pt-6 md:p-8 max-w-full">
      <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
        Audit Dashboard
      </h2>

      {/* Summary Stats */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left transition-all hover:shadow-md",
            "bg-[#E9F8EF]",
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
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left transition-all hover:shadow-md",
            "bg-[#EEF3FF]",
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
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left transition-all hover:shadow-md",
            "bg-[#F3F4F4]",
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
            "flex h-[130px] flex-col rounded-xl border border-[#D1D5DB] bg-white p-5 text-left transition-all hover:shadow-md",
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
      <div className="website-list-panel space-y-4">
        <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
          <h3 className="text-base font-semibold text-[#202124]">Website Audit Results</h3>
          <div className="flex w-full items-center gap-2 sm:w-auto">
            <div className="relative min-w-[200px] flex-1 sm:w-[240px] sm:flex-none">
              <Search
                className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                strokeWidth={1.5}
              />
              <Input
                type="search"
                placeholder="Search projects..."
                className="h-10 w-full rounded-lg border-[#E8ECEF] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-10 w-10 shrink-0 rounded-lg border-[#E8ECEF] bg-white shadow-none"
                >
                  <Filter className="h-4 w-4 text-[#5F6368]" strokeWidth={1.5} />
                  <span className="sr-only">Filter projects</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[200px]">
                <DropdownMenuLabel>Filter by</DropdownMenuLabel>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Platform</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={platformFilter} onValueChange={setPlatformFilter}>
                      <DropdownMenuRadioItem value="all">All</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="web">Web</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="mobile">Mobile</DropdownMenuRadioItem>
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Analytics Tool</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={analyticsToolFilter} onValueChange={setAnalyticsToolFilter}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {analyticsToolOptions.map((tool) => (
                        <DropdownMenuRadioItem key={tool} value={tool}>
                          {displayAnalyticsToolLabel(tool)}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Status</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup 
                      value={(() => {
                        if (actionNeededFilter) return 'action-needed'
                        return statusFilter
                      })()}
                      onValueChange={(value) => {
                        if (value === 'action-needed') {
                          setActionNeededFilter(true)
                          setStatusFilter('all-status')
                        } else {
                          setActionNeededFilter(false)
                          setStatusFilter(value)
                        }
                      }}
                    >
                      <DropdownMenuRadioItem value="all-status">All</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="completed">Completed</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="yet-to-start">Yet to start</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="cancelled">Cancelled</DropdownMenuRadioItem>
                      <DropdownMenuRadioItem value="action-needed">Action needed</DropdownMenuRadioItem>
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
              </DropdownMenuContent>
            </DropdownMenu>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-10 w-10 shrink-0 rounded-lg border-[#E8ECEF] bg-white shadow-none"
                >
                  <ArrowDownWideNarrow className="h-4 w-4 text-[#5F6368]" strokeWidth={1.5} />
                  <span className="sr-only">Sort projects</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[180px]">
                <DropdownMenuLabel>Sort by</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuRadioGroup
                  value={healthSort !== 'none' ? `health-${healthSort}` : sortOrder ?? ''}
                  onValueChange={(value) => {
                    if (value === 'newest' || value === 'oldest') {
                      setSortOrder(value)
                    } else if (value.startsWith('health-')) {
                      const healthValue = value.replace('health-', '') as "asc" | "desc"
                      setHealthSort(healthValue)
                    } else {
                      setSortOrder('')
                      setHealthSort('none')
                    }
                  }}
                >
                  <DropdownMenuRadioItem value="">None</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="newest">Newest First</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="oldest">Oldest First</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="health-asc">Health Score: Low to High</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="health-desc">Health Score: High to Low</DropdownMenuRadioItem>
                </DropdownMenuRadioGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
        <div className="w-full overflow-hidden rounded-lg border border-[#D1D5DB] bg-white">
          <table className="w-full table-fixed border-collapse">
            <colgroup>
              <col className="w-[13%]" />
              <col className="w-[22%]" />
              <col className="w-[11%]" />
              <col className="w-[9%]" />
              <col className="w-[8%]" />
              <col className="w-[9%]" />
              <col className="w-[10%]" />
              <col className="w-[6%]" />
              <col className="w-[12%]" />
            </colgroup>
            <thead>
              <tr className="bg-gray-50">
                <th className={auditTableHeadClass}>Website Name</th>
                <th className={auditTableHeadClass}>Detected Tools</th>
                <th className={auditTableHeadClass}>Selected Tool</th>
                {/* Temporarily hidden: Platform column
                <th className={auditTableHeadClass}>Platform</th>
                */}
                <th className={auditTableHeadClass}>Scan Type</th>
                <th className={auditTableHeadClass}>Audited On</th>
                <th className={auditTableHeadClass}>
                  <button
                    type="button"
                    className="inline-flex max-w-full items-center gap-1 overflow-hidden text-ellipsis"
                    onClick={() =>
                      setHealthSort((prev) => {
                        if (prev === "none") return "desc"
                        if (prev === "desc") return "asc"
                        return "none"
                      })
                    }
                    title="Sort by Overall Score"
                  >
                    Overall Score
                    {healthSort === 'none' && (
                      <ArrowUpDown className="ml-1 h-4 w-4 shrink-0 text-gray-400" />
                    )}
                    {healthSort === 'asc' && (
                      <ArrowUp className="ml-1 h-4 w-4 shrink-0 text-gray-600" />
                    )}
                    {healthSort === 'desc' && (
                      <ArrowDown className="ml-1 h-4 w-4 shrink-0 text-gray-600" />
                    )}
                  </button>
                </th>
                <th className={auditTableHeadClass}>Audit Status</th>
                <th className={cn(auditTableHeadClass, "text-center")}>Result</th>
                <th className={cn(auditTableHeadClass, "text-center")}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {(() => {
                const filteredProjects = getFilteredProjects()
                const paginatedProjects = getPaginatedProjects()
                if (tableLoading) {
                  return (
                    <tr>
                      <td colSpan={9} className="py-8 text-center align-middle text-muted-foreground">
                        Loading projects...
                      </td>
                    </tr>
                  )
                }
                if (filteredProjects.length === 0) {
                  return (
                    <tr>
                      <td colSpan={9} className="py-8 text-center align-middle">
                        <div className="flex flex-col items-center gap-2">
                          <Search className="h-8 w-8 text-gray-400" />
                          <p className="text-gray-500">No projects found</p>
                        </div>
                      </td>
                    </tr>
                  )
                }
                return paginatedProjects.flatMap((project: any) => {
                    const rows = [renderProjectRow(project)]
                    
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
        {/* Pagination Controls */}
        {(() => {
          if (totalCount === 0) return null
          
          return (
            <ProjectPagination
              currentPage={currentPage}
              totalPages={totalPages}
              totalCount={totalCount}
              pageSize={pageSize}
              pageSizeOptions={[10, 25, 50, 100]}
              onPageChange={setCurrentPage}
              onPageSizeChange={(newSize) => {
                setPageSize(newSize)
                setCurrentPage(1)
              }}
            />
          )
        })()}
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

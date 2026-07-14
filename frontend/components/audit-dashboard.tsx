"use client"

import { useState, useEffect, useMemo } from "react"
import { useNavigate } from "react-router-dom"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Input } from "@/components/ui/input"
import { Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown, X, Eye, Filter, ArrowDownWideNarrow, CalendarDays, FileSearch } from "lucide-react"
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { AddDevTestUrlsDialog } from "./add-dev-test-urls-dialog"
import { AuditApiService, AnalyticsPresenceScenario, AnalyticsPresenceAuditSummary, AuditSchedule } from "@/lib/audit-api"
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
  resolveReAuditDialogTypesFromProject,
  scheduleAuditTypeSelectOptions,
} from "@/lib/audit-reaudit-dialog-types"
import { buildAuditResultsPageUrl } from "@/lib/audit-multi-platform"
import type { AuditType } from "@/lib/audit-api"
import { isRunningDbStatus } from "@/lib/audit-project-status"
import {
  anySourceIndicatesAepWebSdk,
  appendAepWebSdkToLabel,
} from "@/lib/quick-scan-detected-tools"
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"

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

// Removed hardcoded auditProjects - now using real data from API

export function AuditDashboard({ onStartAudit, projectId, projectName, projects = [], isLoading = false, onProjectRefresh }: AuditDashboardProps) {
  const navigate = useNavigate()
  const { toast } = useToast()
  // Approval gate: viewers observe everything read-only — no run/schedule/cancel.
  const isViewerUser = isViewerRole(getStoredUserRole())
  // Commented out - summary feature not currently used (referenced in commented-out UI sections)
  // const [summary, setSummary] = useState<AnalyticsPresenceAuditSummary | null>(null)
  // const [loadingSummary, setLoadingSummary] = useState(true)
  const [platformFilter, setPlatformFilter] = useState<string>("all")
  const [analyticsToolFilter, setAnalyticsToolFilter] = useState<string>("")
  const [statusFilter, setStatusFilter] = useState<string>("all-status")
  const [actionNeededFilter, setActionNeededFilter] = useState<boolean>(false)
  const [healthSort, setHealthSort] = useState<"none" | "asc" | "desc">("none")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("")
  const [searchTerm, setSearchTerm] = useState<string>("")
  const [cancellingAudit, setCancellingAudit] = useState<string | null>(null)
  const [showCancelDialog, setShowCancelDialog] = useState<boolean>(false)
  const [projectToCancel, setProjectToCancel] = useState<AuditProjectItem | null>(null)
  const [showDevTestUrlsDialog, setShowDevTestUrlsDialog] = useState<boolean>(false)
  const [projectForUrls, setProjectForUrls] = useState<AuditProjectItem | null>(null)
  const [expandedProjects, setExpandedProjects] = useState<Set<number>>(new Set())
  const [currentPage, setCurrentPage] = useState<number>(1)
  const [pageSize, setPageSize] = useState<number>(10)
  const [showControllerDialog, setShowControllerDialog] = useState<boolean>(false)
  const [showSchedulerLockedDialog, setShowSchedulerLockedDialog] = useState<boolean>(false)
  const [isSchedulerLockedForUser, setIsSchedulerLockedForUser] = useState<boolean>(false)
  const [controllerProject, setControllerProject] = useState<AuditProjectItem | null>(null)
  const [controllerSchedules, setControllerSchedules] = useState<Record<number, AuditSchedule[]>>({})
  const [isControllerLoading, setIsControllerLoading] = useState<boolean>(false)
  const [isControllerSaving, setIsControllerSaving] = useState<boolean>(false)
  const [controllerTargetUrl, setControllerTargetUrl] = useState<string>("")
  const [controllerScheduleType, setControllerScheduleType] = useState<"once" | "interval_days">("once")
  const [controllerRunAt, setControllerRunAt] = useState<string>("")
  const [controllerIntervalDays, setControllerIntervalDays] = useState<number>(7)
  const [controllerAuditType, setControllerAuditType] = useState<string>("launch")
  const [controllerDetectedTypesRev, setControllerDetectedTypesRev] = useState(0)
  const [controllerTargetUrlsText, setControllerTargetUrlsText] = useState<string>("")
  const [controllerRunAtError, setControllerRunAtError] = useState<string>("")
  const [controllerScheduleFilter, setControllerScheduleFilter] = useState<"all" | "active" | "inactive">("all")
  const [controllerSchedulesPage, setControllerSchedulesPage] = useState<number>(1)
  const [controllerSchedulesPageSize] = useState<number>(5)
  const [controllerSchedulesTotalPages, setControllerSchedulesTotalPages] = useState<number>(1)
  const [controllerSchedulesTotalCount, setControllerSchedulesTotalCount] = useState<number>(0)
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
    return raw || "Yet to start"
  }

  const displayAnalyticsToolLabel = (toolRaw: unknown): string => {
    const tool = String(toolRaw ?? "").trim()
    const lower = tool.toLowerCase()
    // Keep stored values intact, but display a simpler UI label.
    if (lower === "adobe experience platform web sdk" || lower.includes("experience platform web sdk")) {
      return "AEP"
    }
    if (lower === "aep web sdk" || lower === "adobe web sdk") return "AEP"
    return tool
  }

  const getSelectedToolLabel = (project: any): string => {
    if (project?.is_multi_platform && Array.isArray(project.latest_audit_types) && project.latest_audit_types.length > 1) {
      return formatDetectedAuditTypesLabel(project.latest_audit_types)
    }
    const runType = String(project?.latest_audit_type || "").trim().toLowerCase()
    if (runType === "gtm") return "Google Tag Manager"
    if (runType === "aep_websdk") return "AEP"
    if (runType === "launch" || runType === "adobe_launch") return "Adobe Launch"
    return project?.project_analytics_tool ? displayAnalyticsToolLabel(project.project_analytics_tool) : "Not specified"
  }

  const formatDetectedAuditTypesLabel = (types: string[]): string => {
    const normalized = Array.from(new Set((types || []).map((t) => String(t || "").trim().toLowerCase()).filter(Boolean)))
    const labels: string[] = []
    if (normalized.includes("gtm")) labels.push("Google Tag Manager")
    if (normalized.includes("adobe_launch")) labels.push("Adobe Launch")
    if (normalized.includes("aep_websdk")) labels.push("AEP Web SDK")
    return labels.length > 0 ? labels.join(" + ") : "Not specified"
  }

  const getDetectedToolsLabel = (project: any): string => {
    const key = String(project?.id || "")
    const storedTypes = detectedAuditTypesByProject[key]
    const resolveBaseLabel = (): string => {
      if (project?.is_multi_platform && Array.isArray(project.latest_audit_types) && project.latest_audit_types.length > 0) {
        return formatDetectedAuditTypesLabel(project.latest_audit_types)
      }
      if (Array.isArray(storedTypes) && storedTypes.length > 0) {
        return formatDetectedAuditTypesLabel(storedTypes)
      }
      if (project?.project_detected_tools) {
        return String(project.project_detected_tools)
      }
      return project?.project_analytics_tool ? displayAnalyticsToolLabel(project.project_analytics_tool) : "Not specified"
    }
    // First-hit resolution can surface a stale source (old audit group / old scan) that
    // predates AEP on the site — if ANY source saw AEP Web SDK, it must show.
    const base = resolveBaseLabel()
    const hasAep = anySourceIndicatesAepWebSdk(
      [project?.latest_audit_types, storedTypes],
      [project?.latest_audit_type, project?.project_detected_tools, project?.project_analytics_tool]
    )
    return hasAep ? appendAepWebSdkToLabel(base) : base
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
    const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user")
    if (!rawUser) {
      setIsSchedulerLockedForUser(false)
      return
    }
    try {
      const parsed = JSON.parse(rawUser)
      const role = String(parsed?.role || "").toLowerCase()
      setIsSchedulerLockedForUser(role.length > 0 && role !== "admin")
    } catch {
      setIsSchedulerLockedForUser(false)
    }
  }, [])

  // Filter projects based on selected filters
  const getFilteredProjects = () => {
    const filtered = projects.filter((project: any) => {
      // Only show projects with production URLs
      if (!project.project_domain_url) {
        return false
      }

      // Only show projects once an analytics tool has been detected/selected.
      // This prevents "Adobe Analytics" (or any default) from showing while detection is in progress.
      if (!project.project_analytics_tool) {
        return false
      }
      
      // Search filter
      if (searchTerm) {
        const searchLower = searchTerm.toLowerCase()
        const projectName = (project.title || project.project_name || '').toLowerCase()
        const analyticsTool = (project.project_analytics_tool || '').toLowerCase()
        const platform = (project.project_platform || '').toLowerCase()
        if (!projectName.includes(searchLower) && 
            !analyticsTool.includes(searchLower) && 
            !platform.includes(searchLower)) {
          return false
        }
      }
      
      // Platform filter
      const platformMatch = platformFilter === "all" || 
        (platformFilter === "web" && (project.project_platform === "Web" || !project.project_platform)) ||
        (platformFilter === "mobile" && project.project_platform === "Mobile")
      
      // Analytics Tool filter
      const matchesAnalyticsToolFilter = (projectToolRaw: unknown, filter: string): boolean => {
        if (!filter) return true
        const projectTool = String(projectToolRaw || "").trim().toLowerCase()
        const f = String(filter || "").trim().toLowerCase()

        if (f === "google tag manager") return projectTool.includes("google tag manager") || projectTool === "gtm"
        if (f === "adobe experience platform web sdk") return projectTool.includes("web sdk") || projectTool.includes("aep")
        if (f === "adobe analytics") return projectTool.includes("adobe analytics")
        if (f === "no analytics") return projectTool.includes("no analytics")

        // Fallback: exact match on raw value
        return String(projectToolRaw || "") === filter
      }

      const analyticsToolMatch = matchesAnalyticsToolFilter(
        project.project_analytics_tool,
        analyticsToolFilter
      )
      
      // Status filter
      const projectStatus = getResolvedProjectStatus(project)
      
      // Handle "Action needed" filter (Completed projects with health_score < 60)
      if (actionNeededFilter) {
        const actionNeededMatch = projectStatus === 'Completed' && 
          project.latest_health_score !== undefined && 
          project.latest_health_score !== null && 
          project.latest_health_score < 60
        return platformMatch && analyticsToolMatch && actionNeededMatch
      }
      
      const statusMatch = statusFilter === "all-status" ||
        (statusFilter === "completed" && projectStatus === "Completed") ||
        (statusFilter === "yet-to-start" && projectStatus === "Yet to start") ||
        (statusFilter === "in-progress" && projectStatus === "In Progress") ||
        (statusFilter === "cancelled" && projectStatus === "Cancelled") ||
        (statusFilter === "failed" && projectStatus === "Failed")
      
      return platformMatch && analyticsToolMatch && statusMatch
    })

    // Apply general sort order (by created date) if health sort is not active
    if (healthSort === "none" && sortOrder) {
      const sorted = [...filtered].sort((a, b) => {
        const dateA = (a as any).created_date ? new Date((a as any).created_date).getTime() : 0
        const dateB = (b as any).created_date ? new Date((b as any).created_date).getTime() : 0
        return sortOrder === "newest" ? dateB - dateA : dateA - dateB
      })
      return sorted
    }

    // Apply health score sorting
    if (healthSort !== "none") {
      const getHealthScore = (p: any) => {
        const hasAuditData = p.latest_status && p.latest_status !== 'Yet to start'
        if (!hasAuditData) return -1 // ensure non-audited sink to bottom
        const score = Number(p.latest_health_score ?? p.xdr_status ?? -1)
        return Number.isFinite(score) ? score : -1
      }

      const sorted = [...filtered].sort((a, b) => {
        const sa = getHealthScore(a)
        const sb = getHealthScore(b)
        if (sa === -1 && sb === -1) return 0
        if (sa === -1) return 1 // a to bottom
        if (sb === -1) return -1 // b to bottom
        return healthSort === 'asc' ? sa - sb : sb - sa
      })

      return sorted
    }

    return filtered
  }

  // Get paginated projects
  const getPaginatedProjects = () => {
    const filtered = getFilteredProjects()
    const startIndex = (currentPage - 1) * pageSize
    const endIndex = startIndex + pageSize
    return filtered.slice(startIndex, endIndex)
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
      projects
        .map((p: any) => p.project_analytics_tool)
        .filter((tool): tool is string => Boolean(tool))
    )
  )

  const analyticsToolOptions = Array.from(
    new Set<string>([...FIXED_ANALYTICS_TOOL_FILTERS, ...uniqueAnalyticsTools])
  )

  const dashboardStats = useMemo(() => {
    const now = new Date()
    const monthStart = new Date(now.getFullYear(), now.getMonth(), 1)
    const quarterStart = new Date(now.getFullYear(), Math.floor(now.getMonth() / 3) * 3, 1)

    const completed = projects.filter((p) => getResolvedProjectStatus(p) === "Completed")
    const yetToStart = projects.filter((p) => getResolvedProjectStatus(p) === "Yet to start")
    const cancelled = projects.filter((p) => getResolvedProjectStatus(p) === "Cancelled")
    const actionNeeded = projects.filter(
      (p) =>
        getResolvedProjectStatus(p) === "Completed" &&
        Number(p.latest_health_score ?? 100) < 60
    )

    const completedThisMonth = completed.filter((p) => {
      if (!p.created_date) return false
      return new Date(String(p.created_date)) >= monthStart
    }).length

    const cancelledThisQuarter = cancelled.filter((p) => {
      if (!p.created_date) return false
      return new Date(String(p.created_date)) >= quarterStart
    }).length

    return {
      completed: completed.length,
      completedThisMonth,
      yetToStart: yetToStart.length,
      cancelled: cancelled.length,
      cancelledThisQuarter,
      actionNeeded: actionNeeded.length,
    }
  }, [projects])

  const auditActionButtonClass =
    "border-primary/30 text-primary hover:bg-primary/5 hover:text-primary disabled:opacity-50"

  // Reset to first page when filters change
  useEffect(() => {
    setCurrentPage(1)
  }, [platformFilter, analyticsToolFilter, statusFilter, actionNeededFilter, healthSort, sortOrder, searchTerm])
  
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
    const tool = String(project?.project_analytics_tool || "").trim().toLowerCase()
    return tool.includes("no analytics")
  }

  const inferAuditTypeFromProjectTool = (project: AuditProjectItem): "adobe_launch" | "aep_websdk" | "gtm" => {
    const tool = String((project as any)?.project_analytics_tool || "").trim().toLowerCase()
    if (!tool) return "adobe_launch"
    if (tool.includes("google tag manager") || tool === "gtm") return "gtm"
    if (tool.includes("web sdk") || tool.includes("aep")) return "aep_websdk"
    if (tool.includes("adobe analytics") || tool.includes("launch")) return "adobe_launch"
    return "adobe_launch"
  }

  const controllerScheduleAuditTypeOptions = useMemo(() => {
    if (!controllerProject?.id) {
      return scheduleAuditTypeSelectOptions(["adobe_launch", "aep_websdk", "gtm"])
    }
    const tool = String((controllerProject as AuditProjectItem & { project_analytics_tool?: string }).project_analytics_tool ?? "").trim()
    const { resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
      id: controllerProject.id,
      project_analytics_tool: tool,
      project_detected_tools: (controllerProject as AuditProjectItem & { project_detected_tools?: string })
        .project_detected_tools,
    })
    return scheduleAuditTypeSelectOptions(resolvedAllowedTypes)
  }, [controllerProject, controllerDetectedTypesRev])

  useEffect(() => {
    const onDetectedUpdate = () => setControllerDetectedTypesRev((n) => n + 1)
    window.addEventListener("detected_audit_types_updated", onDetectedUpdate)
    return () => window.removeEventListener("detected_audit_types_updated", onDetectedUpdate)
  }, [])

  useEffect(() => {
    const allowed = controllerScheduleAuditTypeOptions.map((o) => o.value)
    if (allowed.length === 0) return
    if (!allowed.includes(controllerAuditType)) {
      setControllerAuditType(allowed[0])
    }
  }, [controllerScheduleAuditTypeOptions, controllerAuditType])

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
      const isCompleted = project.latest_status === 'Completed';
      const auditGroupId = String(project.audit_group_id || "").trim() || undefined
      const activePlatform = (project.latest_audit_type || project.latest_audit_types?.[0]) as AuditType | undefined

      let auditId: number | undefined
      if (!auditGroupId && project.latest_audit_session_id) {
        try {
          const audit = await AuditApiService.getAuditBySessionId(project.latest_audit_session_id);
          auditId = audit?.id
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
          auditType: auditGroupId ? undefined : inferAuditTypeFromProjectTool(project),
          skipLoading: isCompleted,
        })
      );
    } catch (error) {
      console.error('Error opening audit results:', error);
      navigate(
        buildAuditResultsPageUrl({
          projectId: project.id,
          auditSessionId: project.latest_audit_session_id,
          auditType: inferAuditTypeFromProjectTool(project),
        })
      );
    }
  };

  // Helper function to handle viewing audit by fetching from project
  const handleViewAuditByProject = (project: any) => async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      if (project.audit_group_id && project.is_multi_platform) {
        const isCompleted = project.latest_status === "Completed"
        navigate(
          buildAuditResultsPageUrl({
            projectId: project.id,
            auditGroupId: project.audit_group_id,
            activePlatform: (project.latest_audit_type || project.latest_audit_types?.[0]) as AuditType | undefined,
            skipLoading: isCompleted,
          })
        )
        return
      }

      const projectAudits = await AuditApiService.getProjectAudits(project.id);
      const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : [];
      if (audits.length > 0 && audits[0].audit_session_id) {
        const latestAudit = audits[0];
        const auditGroupId = String(latestAudit.audit_group_id || latestAudit.technical_details?.audit_group_id || "").trim() || undefined

        const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"];
        const isCompleted = latestAudit.overall_status && completedStatuses.includes(latestAudit.overall_status.toUpperCase());

        navigate(
          buildAuditResultsPageUrl({
            projectId: project.id,
            auditGroupId,
            activePlatform: auditGroupId
              ? (normalizeAuditTypeValue(latestAudit.technical_details?.audit_type) || undefined)
              : undefined,
            auditSessionId: latestAudit.audit_session_id,
            auditId: latestAudit.id,
            auditType: auditGroupId ? undefined : inferAuditTypeFromProjectTool(project),
            skipLoading: Boolean(isCompleted),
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
    if (onProjectRefresh) {
      onProjectRefresh()
    }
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
  const handleCancelAuditConfirm = async () => {
    if (!projectToCancel) {
      setShowCancelDialog(false)
      return
    }

    const project = projectToCancel
    setShowCancelDialog(false)

    const sessionIds = new Set<string>()
    if (project.latest_audit_session_id) {
      sessionIds.add(String(project.latest_audit_session_id))
    }

    if (project.id) {
      try {
        const projectAudits = await AuditApiService.getProjectAudits(project.id)
        const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
        for (const audit of audits) {
          if (
            isRunningDbStatus(audit?.overall_status) &&
            audit?.audit_session_id
          ) {
            sessionIds.add(String(audit.audit_session_id))
          }
        }
      } catch (error) {
        console.error("Error fetching project audits for cancel:", error)
      }
    }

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
      ? String(project.latest_audit_session_id)
      : Array.from(sessionIds)[0]
    const cancellingKey = project.id != null ? `project:${project.id}` : primarySessionId

    try {
      setCancellingAudit(cancellingKey)
      const results = await Promise.allSettled(
        Array.from(sessionIds).map((id) => AuditApiService.cancelAudit(id))
      )
      const failed = results.filter((r) => r.status === "rejected")
      if (failed.length === results.length) {
        const first = failed[0] as PromiseRejectedResult
        const errorMessage =
          first.reason instanceof Error
            ? first.reason.message
            : "Failed to cancel diagnosis"
        toast({
          title: "Failed to cancel diagnosis",
          description: String(errorMessage),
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
    } catch (error: unknown) {
      const errorMessage =
        error instanceof Error ? error.message : "Failed to cancel diagnosis"
      toast({
        title: "Failed to cancel diagnosis",
        description: String(errorMessage),
        variant: "destructive",
      })
    } finally {
      setCancellingAudit(null)
      setProjectToCancel(null)
    }
  }

  const parseBackendDateTime = (value?: string | null): Date | null => {
    if (!value) return null
    // Backend sometimes returns timezone-naive ISO strings.
    // Treat those values as UTC to keep schedule display aligned with selected dashboard time.
    const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/.test(value)
    const normalized = hasTimezone ? value : `${value}Z`
    const date = new Date(normalized)
    if (Number.isNaN(date.getTime())) return null
    return date
  }

  const toLocalDateTimeInput = (isoString?: string | null): string => {
    if (!isoString) return ""
    const date = parseBackendDateTime(isoString)
    if (!date) return ""
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    return local.toISOString().slice(0, 16)
  }

  const formatControllerDateTime = (value?: string | null): string => {
    if (!value) return "--"
    const date = parseBackendDateTime(value)
    if (!date) return "--"
    return date.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    })
  }

  const getScheduleTimingLabel = (schedule: AuditSchedule): string => {
    if (schedule.schedule_type === "interval_days") {
      return `Next run: ${formatControllerDateTime(schedule.next_run_at || schedule.run_at)}`
    }
    if (schedule.last_run_at) {
      return `Ran at: ${formatControllerDateTime(schedule.last_run_at)}`
    }
    return `Scheduled at: ${formatControllerDateTime(schedule.run_at || schedule.next_run_at)}`
  }

  const nowLocalDateTimeInput = (): string => {
    const now = new Date()
    const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    return local.toISOString().slice(0, 16)
  }

  const isPastDateTimeInput = (value: string): boolean => {
    if (!value) return false
    return new Date(value).getTime() < Date.now()
  }

  const activeSchedulesForProject = (projectId: number): AuditSchedule[] =>
    (controllerSchedules[projectId] || []).filter((schedule) => schedule.is_active)

  const loadProjectSchedules = async (
    projectId: number,
    page: number = controllerSchedulesPage,
    status: "all" | "active" | "inactive" = controllerScheduleFilter
  ) => {
    const response = await AuditApiService.getProjectAuditSchedules(
      projectId,
      true,
      page,
      controllerSchedulesPageSize,
      status
    )
    setControllerSchedules((prev) => ({
      ...prev,
      [projectId]: response.schedules || [],
    }))
    setControllerSchedulesPage(response.page || page)
    setControllerSchedulesTotalPages(response.total_pages || 1)
    setControllerSchedulesTotalCount(response.count || 0)
  }

  const handleOpenControllerDialog = async (project: AuditProjectItem, e: React.MouseEvent) => {
    e.stopPropagation()
    if (isNoAnalyticsProject(project)) {
      toast({
        title: "Controller unavailable",
        description: "No analytics implementation detected for this site.",
        variant: "destructive",
      })
      return
    }
    const params = new URLSearchParams({
      projectId: String(project.id),
      projectName: String(project.title || project.project_name || "Project"),
      targetUrl: String(project.project_domain_url || ""),
      analyticsTool: String(project.project_analytics_tool || ""),
    })
    navigate(`/audit/controller?${params.toString()}`)
  }

  const handleCreateSchedule = async () => {
    if (!controllerProject) return
    if (!controllerTargetUrl.trim()) {
      toast({
        title: "Target URL required",
        description: "Please provide a target URL.",
        variant: "destructive",
      })
      return
    }
    const parsedTargetUrls = Array.from(
      new Set(
        controllerTargetUrlsText
          .split(/[\n,]/)
          .map((u) => u.trim())
          .filter(Boolean)
          .map((u) => (u.startsWith("http://") || u.startsWith("https://") ? u : `https://${u}`))
      )
    ).slice(0, 25)
    if (parsedTargetUrls.length === 0) {
      toast({
        title: "URL list required",
        description: "Please provide at least one URL to audit.",
        variant: "destructive",
      })
      return
    }
    const normalizedProjectUrl = controllerTargetUrl.startsWith("http://") || controllerTargetUrl.startsWith("https://")
      ? controllerTargetUrl
      : `https://${controllerTargetUrl}`
    const invalidDomainUrl = parsedTargetUrls.find((value) => {
      try {
        const projectHost = new URL(normalizedProjectUrl).hostname.replace(/^www\./i, "")
        const candidateHost = new URL(value).hostname.replace(/^www\./i, "")
        return projectHost !== candidateHost
      } catch {
        return true
      }
    })
    if (invalidDomainUrl) {
      toast({
        title: "Invalid URL domain",
        description: "All URLs must belong to the same project domain.",
        variant: "destructive",
      })
      return
    }
    if (controllerScheduleType === "once" && !controllerRunAt) {
      toast({
        title: "Date and time required",
        description: "Please choose date and time for a one-time schedule.",
        variant: "destructive",
      })
      return
    }
    if (controllerRunAt && isPastDateTimeInput(controllerRunAt)) {
      toast({
        title: "Invalid date/time",
        description: "Schedule time cannot be in the past.",
        variant: "destructive",
      })
      setControllerRunAtError("Past time is not allowed.")
      return
    }
    setControllerRunAtError("")
    if (controllerScheduleType === "interval_days" && (!controllerIntervalDays || controllerIntervalDays < 1)) {
      toast({
        title: "Invalid interval",
        description: "Interval days must be at least 1.",
        variant: "destructive",
      })
      return
    }

    try {
      setIsControllerSaving(true)
      await AuditApiService.createAuditSchedule({
        project_id: controllerProject.id,
        target_url: controllerTargetUrl.trim(),
        target_urls: parsedTargetUrls,
        audit_type: controllerAuditType,
        audit_depth: "single",
        schedule_type: controllerScheduleType,
        run_at: controllerRunAt ? new Date(controllerRunAt).toISOString() : undefined,
        interval_days: controllerScheduleType === "interval_days" ? controllerIntervalDays : undefined,
      })
      await loadProjectSchedules(controllerProject.id, 1, controllerScheduleFilter)
      toast({
        title: "Schedule created",
        description: "Audit controller schedule created successfully.",
      })
    } catch (error) {
      console.error("Error creating audit schedule:", error)
      toast({
        title: "Failed to create schedule",
        description: "Please check the form and try again.",
        variant: "destructive",
      })
    } finally {
      setIsControllerSaving(false)
    }
  }

  const handleStopSchedule = async (schedule: AuditSchedule) => {
    try {
      await AuditApiService.updateAuditSchedule(schedule.id, { is_active: false })
      await loadProjectSchedules(schedule.project_id, controllerSchedulesPage, controllerScheduleFilter)
      toast({
        title: "Schedule stopped",
        description: "Audit controller schedule has been stopped.",
      })
    } catch (error) {
      console.error("Error stopping schedule:", error)
      toast({
        title: "Failed to stop schedule",
        description: "Please try again.",
        variant: "destructive",
      })
    }
  }

  const handleRunScheduleNow = async (schedule: AuditSchedule) => {
    try {
      await AuditApiService.runAuditScheduleNow(schedule.id)
      await loadProjectSchedules(schedule.project_id, controllerSchedulesPage, controllerScheduleFilter)
      if (onProjectRefresh) onProjectRefresh()
      toast({
        title: "Audit started",
        description: "Scheduled audit triggered successfully.",
      })
    } catch (error) {
      console.error("Error triggering scheduled audit:", error)
      toast({
        title: "Failed to trigger scheduled audit",
        description: "Please try again.",
        variant: "destructive",
      })
    }
  }

  const handleControllerFilterChange = async (value: "all" | "active" | "inactive") => {
    if (!controllerProject) return
    setControllerScheduleFilter(value)
    setControllerSchedulesPage(1)
    setIsControllerLoading(true)
    try {
      await loadProjectSchedules(controllerProject.id, 1, value)
    } catch (error) {
      console.error("Error applying schedule filter:", error)
      toast({
        title: "Failed to filter schedules",
        description: "Please try again.",
        variant: "destructive",
      })
    } finally {
      setIsControllerLoading(false)
    }
  }

  const handleControllerPageChange = async (page: number) => {
    if (!controllerProject) return
    setIsControllerLoading(true)
    try {
      await loadProjectSchedules(controllerProject.id, page, controllerScheduleFilter)
    } catch (error) {
      console.error("Error loading schedule page:", error)
      toast({
        title: "Failed to load schedules",
        description: "Please try again.",
        variant: "destructive",
      })
    } finally {
      setIsControllerLoading(false)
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
      const getSourceUrlForScenario = (scenario: any, index: number) => latestAudit.url || '/';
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
      const filename = generateFilename(latestAudit.url || '', format);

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
    if (status === "Cancelled" || status === "Canceled") {
      return (
        <div className="flex justify-center">
          <span className="text-sm text-muted-foreground">--</span>
        </div>
      )
    }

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
    return (
      <TableRow 
        key={`${project.id}-${urlType}`}
        className={`group ${bgColor}`}
      >
        <TableCell className="font-medium max-w-[200px] pl-8">
          <div className="flex items-center gap-1.5">
            <span className={`text-xs ${labelColor} font-semibold`}>{label}</span>
            <span className="truncate text-sm">{url}</span>
          </div>
        </TableCell>
        <TableCell className="text-center break-words">
          {getDetectedToolsLabel(project)}
        </TableCell>
        <TableCell className="text-center break-words">
          {getSelectedToolLabel(project)}
        </TableCell>
        <TableCell className="text-center">{project.project_platform || 'Web'}</TableCell>
        <TableCell className="text-center">--</TableCell>
        <TableCell className="text-center">--</TableCell>
        <TableCell className="text-center">
          <Badge variant="secondary" className="bg-gray-100 text-gray-700">Yet to start</Badge>
        </TableCell>
        <TableCell className="text-center">
          <span className="text-sm text-muted-foreground">--</span>
        </TableCell>
        <TableCell className="text-center sticky right-0 bg-inherit z-10">
          <div className="flex gap-2 justify-center">
            <Button 
              size="sm" 
              variant="outline" 
              className="w-[95px] justify-center"
              onClick={(e) => {
                e.stopPropagation()
                onStartAudit(project.title || project.project_name, url, {
                  preferredAuditType:
                    normalizeAuditTypeValue(project.latest_audit_type) || undefined,
                })
              }}
              disabled={isProjectInProgress(project) || noAnalytics}
              title={
                noAnalytics
                  ? 'No analytics implementation detected for this site'
                  : isProjectInProgress(project)
                    ? 'This audit is already in progress.'
                    : `Start audit for ${label} URL`
              }
            >
              <RefreshCw className="h-4 w-4 mr-1" />
              Audit
            </Button>
          </div>
        </TableCell>
      </TableRow>
    )
  }

  // Helper function to render main project row
  const renderProjectRow = (project: any): React.ReactElement => {
    const noAnalytics = isNoAnalyticsProject(project)
    const auditDisabled = isProjectInProgress(project) || noAnalytics
    const activeSchedules = activeSchedulesForProject(project.id)
    const hasActiveSchedule = activeSchedules.length > 0
    const scheduleSummary = hasActiveSchedule
      ? activeSchedules[0].schedule_type === "interval_days"
        ? `Every ${activeSchedules[0].interval_days} day(s)`
        : `At ${formatControllerDateTime(activeSchedules[0].next_run_at || activeSchedules[0].run_at)}`
      : null
    const projectStatus = getResolvedProjectStatus(project)
    const showCancel =
      projectStatus === "In Progress" || isRunningDbStatus(project.latest_status)
    return (
      <TableRow 
        key={project.audit_row_id || `${project.id || "project"}-${project.latest_audit_session_id || project.created_date || project.title}`}
        className="group border-b border-[#E8ECEF] hover:bg-[#F8F9FA]"
      >
        <TableCell className="max-w-[200px] px-5 py-3.5 font-medium text-[#202124]">
          <div className="flex items-center gap-1.5">
            <span className="truncate flex-1">{project.title || project.project_name}</span>
          </div>
        </TableCell>
        <TableCell className="break-words px-5 py-3.5 text-left text-[13px] text-[#5F6368]">
          {getDetectedToolsLabel(project)}
        </TableCell>
        <TableCell className="break-words px-5 py-3.5 text-left text-[13px] text-[#5F6368]">
          {getSelectedToolLabel(project)}
        </TableCell>
        <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">{project.project_platform || 'Web'}</TableCell>
        <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">{project.created_date ? new Date(project.created_date).toLocaleDateString() : 'N/A'}</TableCell>
        <TableCell className="px-5 py-3.5 text-left">
          {renderHealthScoreCell(project)}
        </TableCell>
        <TableCell className="px-5 py-3.5 text-left">
          <Badge className={`${getStatusColor(projectStatus)} whitespace-nowrap`} variant="secondary">
            {projectStatus}
          </Badge>
          {hasActiveSchedule && (
            <div className="mt-1">
              <Badge variant="outline" className="text-[10px]">
                {scheduleSummary}
              </Badge>
            </div>
          )}
        </TableCell>
        <TableCell className="px-5 py-3.5 text-center">
          {renderAuditResultButton(project)}
        </TableCell>
        <TableCell className="sticky right-0 z-10 overflow-visible bg-inherit px-5 py-3.5 text-center">
          {isViewerUser ? (
            <span className="block text-center text-gray-400">—</span>
          ) : (
          <div
            className={cn(
              "mx-auto inline-flex w-max flex-nowrap items-center justify-center",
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
                onStartAudit(project.title || project.project_name, project.project_domain_url, {
                  preferredAuditType:
                    normalizeAuditTypeValue(project.latest_audit_type) || undefined,
                })
              }}
              disabled={auditDisabled}
              title={
                noAnalytics
                  ? "No analytics implementation detected for this site"
                  : isProjectInProgress(project)
                    ? "This audit is already in progress."
                    : "Audit"
              }
            >
              <FileSearch className={cn("h-4 w-4", !showCancel && "mr-1")} aria-hidden />
              {!showCancel ? "Audit" : <span className="sr-only">Audit</span>}
            </Button>
            <Button
              size={showCancel ? "icon-sm" : "xsmall"}
              variant="outline"
              className={cn(
                auditActionButtonClass,
                !showCancel && "shrink-0 justify-center gap-1 px-2.5 whitespace-nowrap",
                showCancel && "shrink-0 gap-0"
              )}
              onClick={(e) => {
                if (isSchedulerLockedForUser) {
                  e.stopPropagation()
                  setShowSchedulerLockedDialog(true)
                  return
                }
                handleOpenControllerDialog(project, e)
              }}
              disabled={noAnalytics}
              title={
                noAnalytics
                  ? "No analytics implementation detected for this site"
                  : isSchedulerLockedForUser
                    ? "Available under licensed plans"
                    : "Schedule"
              }
              aria-disabled={noAnalytics}
            >
              <CalendarDays
                className={cn("shrink-0", showCancel ? "h-4 w-4" : "h-3.5 w-3.5")}
                aria-hidden
              />
              {!showCancel ? "Schedule" : <span className="sr-only">Schedule</span>}
            </Button>
            {showCancel && (
              <Button
                size="xsmall"
                variant="destructive"
                className="shrink-0 justify-center gap-1 px-2.5 whitespace-nowrap"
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
            )}
          </div>
          )}
        </TableCell>
      </TableRow>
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
                  {loadingSummary ? "..." : `${Math.round(summary?.average_health_score || 0)}%`}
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
                  value={healthSort !== 'none' ? `health-${healthSort}` : sortOrder || ''}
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
        <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
          <Table className="table-fixed">
            <TableHeader>
              <TableRow className="border-b border-[#D1D5DB] hover:bg-transparent">
                <TableHead className="dashboard-table-head w-[12%] px-5 py-3.5 text-left font-semibold">Website Name</TableHead>
                <TableHead className="dashboard-table-head w-[11%] px-5 py-3.5 text-left font-semibold">Detected Tools</TableHead>
                <TableHead className="dashboard-table-head w-[11%] px-5 py-3.5 text-left font-semibold">Selected Tool</TableHead>
                <TableHead className="dashboard-table-head w-[8%] px-5 py-3.5 text-left font-semibold">Platform</TableHead>
                <TableHead className="dashboard-table-head w-[9%] px-5 py-3.5 text-left font-semibold">Audited On</TableHead>
                <TableHead className="dashboard-table-head w-[9%] px-5 py-3.5 text-left font-semibold">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1"
                    onClick={() => setHealthSort(prev => prev === 'none' ? 'desc' : prev === 'desc' ? 'asc' : 'none')}
                    title="Sort by Overall Score"
                  >
                    Overall Score
                    {healthSort === 'none' && (
                      <ArrowUpDown className="ml-1 h-4 w-4 text-gray-400" />
                    )}
                    {healthSort === 'asc' && (
                      <ArrowUp className="ml-1 h-4 w-4 text-gray-600" />
                    )}
                    {healthSort === 'desc' && (
                      <ArrowDown className="ml-1 h-4 w-4 text-gray-600" />
                    )}
                  </button>
                </TableHead>
                <TableHead className="dashboard-table-head w-[9%] px-5 py-3.5 text-left font-semibold">Audit Status</TableHead>
                <TableHead className="dashboard-table-head w-[7%] px-5 py-3.5 text-center font-semibold">Result</TableHead>
                <TableHead className="dashboard-table-head sticky right-0 z-20 w-[24%] bg-white px-5 py-3.5 text-center font-semibold">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(() => {
                const filteredProjects = getFilteredProjects()
                const paginatedProjects = getPaginatedProjects()
                if (isLoading) {
                  return (
                    <TableRow>
                      <TableCell colSpan={9} className="text-center py-8 text-muted-foreground">
                        Loading projects...
                      </TableCell>
                    </TableRow>
                  )
                }
                if (filteredProjects.length === 0) {
                  return (
                    <TableRow>
                      <TableCell colSpan={9} className="text-center py-8">
                        <div className="flex flex-col items-center gap-2">
                          <Search className="h-8 w-8 text-gray-400" />
                          <p className="text-gray-500">No projects found</p>
                        </div>
                      </TableCell>
                    </TableRow>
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
            </TableBody>
          </Table>
        </div>
        {/* Pagination Controls */}
        {(() => {
          const filteredProjects = getFilteredProjects()
          const totalPages = Math.ceil(filteredProjects.length / pageSize) || 1
          
          if (filteredProjects.length === 0) return null
          
          return (
            <ProjectPagination
              currentPage={currentPage}
              totalPages={totalPages}
              totalCount={filteredProjects.length}
              pageSize={pageSize}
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

      <AlertDialog open={showSchedulerLockedDialog} onOpenChange={setShowSchedulerLockedDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Licensed Feature</AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="space-y-1 text-sm text-muted-foreground">
                <p className="m-0">
                  Scheduler is available only for product pack.
                </p>
                <p className="m-0">
                  Please contact truemeasure.support@xerago.com to activate.
                </p>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogAction onClick={() => setShowSchedulerLockedDialog(false)}>
              OK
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
          projectName={projectForUrls.title || projectForUrls.project_name || ''}
          currentDevUrl={projectForUrls.project_dev_url}
          currentTestUrl={projectForUrls.project_qa_url}
        />
      )}

      {/* Audit Controller Dialog */}
      <Dialog open={showControllerDialog} onOpenChange={setShowControllerDialog}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Audit Controller</DialogTitle>
            <DialogDescription>
              Schedule one-time or recurring audits for {controllerProject?.title || controllerProject?.project_name || "project"}.
            </DialogDescription>
          </DialogHeader>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-sm font-medium">Target URL</label>
              <Input
                value={controllerTargetUrl}
                onChange={(e) => setControllerTargetUrl(e.target.value)}
                placeholder="https://example.com"
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Schedule Type</label>
              <select
                className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                value={controllerScheduleType}
                onChange={(e) => setControllerScheduleType(e.target.value as "once" | "interval_days")}
              >
                <option value="once">One-time</option>
                <option value="interval_days">Recurring (days)</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Date & Time</label>
              <Input
                type="datetime-local"
                value={controllerRunAt}
                onChange={(e) => {
                  const next = e.target.value
                  if (next && isPastDateTimeInput(next)) {
                    setControllerRunAtError("Past time is not allowed.")
                    return
                  }
                  setControllerRunAtError("")
                  setControllerRunAt(next)
                }}
                min={nowLocalDateTimeInput()}
                className={controllerRunAtError ? "border-red-500 focus-visible:ring-red-500" : ""}
              />
              {controllerRunAtError ? (
                <p className="text-xs text-red-600">{controllerRunAtError}</p>
              ) : (
                <p className="text-xs text-muted-foreground">Only current/future date-time can be selected.</p>
              )}
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Interval (days)</label>
              <Input
                type="number"
                min={1}
                value={controllerIntervalDays}
                onChange={(e) => setControllerIntervalDays(Number(e.target.value))}
                disabled={controllerScheduleType !== "interval_days"}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Audit Type</label>
              <select
                className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                value={controllerAuditType}
                onChange={(e) => setControllerAuditType(e.target.value)}
              >
                {controllerScheduleAuditTypeOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1 md:col-span-2">
              <label className="text-sm font-medium">URL Audit List (max 25)</label>
              <textarea
                className="w-full min-h-[90px] rounded-md border border-input bg-muted px-3 py-2 text-sm text-muted-foreground cursor-not-allowed"
                value={controllerTargetUrlsText}
                readOnly
                placeholder={`https://example.com/page-1\nhttps://example.com/page-2`}
              />
              <p className="text-xs text-muted-foreground">
                Auto-filled from latest audited/scheduled URLs.
              </p>
            </div>
          </div>

          <div className="space-y-2 border rounded-md p-3">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium">Existing Schedules</p>
              <div className="flex items-center gap-2">
                <select
                  className="h-8 rounded-md border border-input bg-background px-2 text-xs"
                  value={controllerScheduleFilter}
                  onChange={(e) => handleControllerFilterChange(e.target.value as "all" | "active" | "inactive")}
                >
                  <option value="all">All</option>
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
                <p className="text-xs text-muted-foreground">
                  {controllerSchedulesTotalCount} total
                </p>
              </div>
            </div>
            {isControllerLoading ? (
              <p className="text-sm text-muted-foreground">Loading schedules...</p>
            ) : (controllerProject && (controllerSchedules[controllerProject.id] || []).length > 0) ? (
              <div className="space-y-2 max-h-44 overflow-auto">
                {(controllerSchedules[controllerProject.id] || []).map((schedule) => (
                  <div key={schedule.id} className="border rounded-md p-2 flex items-center justify-between gap-2">
                    <div className="text-xs">
                      <p className="font-medium">
                        {schedule.schedule_type === "interval_days"
                          ? `Every ${schedule.interval_days} day(s)`
                          : "One-time schedule"}
                      </p>
                      <p className="text-muted-foreground">
                        {getScheduleTimingLabel(schedule)} | Status: {schedule.last_status || "scheduled"}
                      </p>
                      {Array.isArray(schedule.target_urls) && schedule.target_urls.length > 0 && (
                        <div className="mt-1 space-y-0.5 text-muted-foreground">
                          {schedule.target_urls.slice(0, 3).map((url, index) => (
                            <p key={`${schedule.id}-${index}`} className="truncate max-w-[460px]" title={url}>
                              - {url}
                            </p>
                          ))}
                          {schedule.target_urls.length > 3 && (
                            <p className="text-[11px]">+{schedule.target_urls.length - 3} more URL(s)</p>
                          )}
                        </div>
                      )}
                    </div>
                    <div className="flex gap-1">
                      {schedule.is_active ? (
                        <>
                          <Button size="sm" variant="outline" onClick={() => handleRunScheduleNow(schedule)}>
                            Run now
                          </Button>
                          <Button size="sm" variant="destructive" onClick={() => handleStopSchedule(schedule)}>
                            Stop
                          </Button>
                        </>
                      ) : (
                        <Badge variant="secondary">Inactive</Badge>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No schedules configured.</p>
            )}
            <div className="flex items-center justify-between pt-1">
              <p className="text-xs text-muted-foreground">
                Page {controllerSchedulesPage} of {controllerSchedulesTotalPages}
              </p>
              <div className="flex gap-1">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleControllerPageChange(controllerSchedulesPage - 1)}
                  disabled={isControllerLoading || controllerSchedulesPage <= 1}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => handleControllerPageChange(controllerSchedulesPage + 1)}
                  disabled={isControllerLoading || controllerSchedulesPage >= controllerSchedulesTotalPages}
                >
                  Next
                </Button>
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setShowControllerDialog(false)}>
              Close
            </Button>
            <Button onClick={handleCreateSchedule} disabled={isControllerSaving}>
              {isControllerSaving ? "Saving..." : "Create Schedule"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

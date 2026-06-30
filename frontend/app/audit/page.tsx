"use client"

import { useState, useEffect, useCallback, useRef, useMemo } from "react"
import { useSearchParams, useNavigate } from "react-router-dom"
import { AuditDashboard } from "@/components/audit-dashboard"
import { AuditLoading } from "@/components/audit-loading"
import { AuditResults } from "@/components/audit-results-real"
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog"
import { UrlListAuditDialog } from "@/components/url-list-audit-dialog"
import { LauncherChoiceDialog } from "@/components/launcher-choice-dialog"
import { ProjectSelectionDialog } from "@/components/project-selection-dialog"
import { auditWebSocket } from "@/services/audit-websocket"
import { AuditApiService, type AuditType } from "@/lib/audit-api"
import {
  saveActiveAuditSession,
  readActiveAuditSession,
  clearActiveAuditSession,
  buildAuditPageSearchParams,
} from "@/lib/active-audit-session"
import { buildAuditDashboardRows } from "@/lib/audit-dashboard-rows"
import {
  collectInProgressAuditSessionIds,
  isAuditRunFinished,
} from "@/lib/audit-in-progress-polling"
import {
  collectAuditTypesFromAuditHistory,
  normalizeAuditTypeValue,
  resolveReAuditDialogTypesFromProject,
} from "@/lib/audit-reaudit-dialog-types"
import {
  GTM_CONNECT_RESUME_PARAM,
  peekGtmOAuthResumeProjectId,
} from "@/lib/audit-gtm-connection"
import { canAuditAnySite, getStoredUserRole } from "@/lib/user-roles"
import {
  persistProjectSelectedTool,
  resolveProjectAnalyticsToolFromSelection,
} from "@/lib/project-analytics-tool"
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog"

function normalizeProjectProductionUrl(project: {
  project_domain_url?: string
  project_url?: string
}): string | null {
  const raw = String(project.project_domain_url || project.project_url || "").trim()
  if (!raw) return null
  const withScheme = raw.startsWith("http://") || raw.startsWith("https://") ? raw : `https://${raw}`
  try {
    new URL(withScheme)
    return withScheme
  } catch {
    return null
  }
}

export default function AuditPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const isOpenedInNewTab = searchParams.get('fromNewTab') === 'true'
  const initialAuditId = searchParams.get('auditId')
  const initialAuditSessionId = searchParams.get('auditSessionId')
  const initialProjectId = searchParams.get('projectId')
  const initialDepth = searchParams.get('auditDepth') // Get depth from URL
  const skipLoading = searchParams.get('skipLoading') === 'true' // Skip loading view for completed audits
  const shouldResumeGtmConnect = searchParams.get(GTM_CONNECT_RESUME_PARAM) === "1"
  const hasAuditContextInUrl = Boolean(initialAuditId || initialAuditSessionId)

  const [view, setView] = useState<"dashboard" | "checking" | "loading" | "results">(
    isOpenedInNewTab && initialAuditSessionId
      ? (skipLoading ? "results" : "checking")
      : shouldResumeGtmConnect && hasAuditContextInUrl
        ? "results"
        : "dashboard"
  )
  const [isCheckingAuditStatus, setIsCheckingAuditStatus] = useState(false)
  // True when the user opened the Results page via "Live Result" while the audit is still running.
  const [isLiveResults, setIsLiveResults] = useState(false)
  const [selectedProject, setSelectedProject] = useState<any>(null)
  const [showProjectDialog, setShowProjectDialog] = useState(false)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [showUrlListDialog, setShowUrlListDialog] = useState(false)
  const [urlListFromWizard, setUrlListFromWizard] = useState(false)
  const [pendingWizardInfra, setPendingWizardInfra] = useState(true)
  const [reAuditUrls, setReAuditUrls] = useState<string[]>([])
  const [reAuditType, setReAuditType] = useState<AuditType>("adobe_launch")
  const [reAuditAllowedTypes, setReAuditAllowedTypes] = useState<AuditType[]>(["adobe_launch"])
  const [urlListDialogContext, setUrlListDialogContext] = useState<"reaudit" | "initial">("reaudit")
  const [diagnosisInteractionScope, setDiagnosisInteractionScope] = useState<string[]>(() => {
    const fromUrl = searchParams.get("interactionScope")
    if (fromUrl) {
      return fromUrl.split(",").map((v) => v.trim()).filter(Boolean)
    }
    return readActiveAuditSession()?.interactionScope || []
  })
  const [showLauncherDialog, setShowLauncherDialog] = useState(false)
  const [launcherDetection, setLauncherDetection] = useState<{ adobe: boolean; gtm: boolean; error?: string } | null>(null)
  const [detectingLauncher, setDetectingLauncher] = useState(false)
  const [pendingDepth, setPendingDepth] = useState<string | null>(null)
  const [chosenAuditType, setChosenAuditType] = useState<AuditType>("adobe_launch")
  const [auditDepth, setAuditDepth] = useState<string>(initialDepth || "10") // Use depth from URL if available
  const [currentAuditId, setCurrentAuditId] = useState<number | null>(
    initialAuditId ? parseInt(initialAuditId) : null
  )
  const [currentAuditSessionId, setCurrentAuditSessionId] = useState<string | null>(
    initialAuditSessionId || null
  )
  const [projects, setProjects] = useState<any[]>([])
  const [isProjectsLoading, setIsProjectsLoading] = useState(true)
  const hasLoadedProjectsOnceRef = useRef(false)
  const hasCheckedInitialAuditStatusRef = useRef(false)
  const hasSwitchedToResultsRef = useRef(
    shouldResumeGtmConnect && hasAuditContextInUrl
  )
  const hasRestoredFromStorageRef = useRef(false)
  const canAuditAnySiteUser = canAuditAnySite(getStoredUserRole())
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()

  const AUDIT_TYPE_BY_SESSION_STORAGE_KEY = "audit_type_by_session_id"

  const normalizeAuditType = useCallback((value: unknown): AuditType | "" => {
    const raw = String(value || "").trim().toLowerCase()
    if (!raw) return ""
    if (raw === "launch" || raw === "adobe_launch") return "adobe_launch"
    if (raw === "gtm") return "gtm"
    if (raw === "aep_websdk" || raw === "aep") return "aep_websdk"
    return ""
  }, [])

  const saveAuditTypeForSession = useCallback((sessionId: string, auditType: AuditType) => {
    if (!sessionId) return
    try {
      const raw = localStorage.getItem(AUDIT_TYPE_BY_SESSION_STORAGE_KEY)
      const parsed = raw ? JSON.parse(raw) : {}
      const next = parsed && typeof parsed === "object" ? parsed : {}
      next[sessionId] = auditType
      localStorage.setItem(AUDIT_TYPE_BY_SESSION_STORAGE_KEY, JSON.stringify(next))
    } catch {
      // Non-blocking storage write.
    }
  }, [])

  const switchToResultsOnce = useCallback((auditId?: number | null) => {
    if (hasSwitchedToResultsRef.current) return
    hasSwitchedToResultsRef.current = true
    clearActiveAuditSession()
    if (auditId && auditId !== currentAuditId) {
      setCurrentAuditId(auditId)
    }
    setView("results")
  }, [currentAuditId])

  const loadProjects = useCallback(async () => {
    if (!hasLoadedProjectsOnceRef.current) {
      setIsProjectsLoading(true)
    }
    try {
      let persistedAuditTypeBySession: Record<string, string> = {}
      try {
        const raw = localStorage.getItem(AUDIT_TYPE_BY_SESSION_STORAGE_KEY)
        const parsed = raw ? JSON.parse(raw) : {}
        persistedAuditTypeBySession = parsed && typeof parsed === "object" ? parsed : {}
      } catch {
        persistedAuditTypeBySession = {}
      }

      const dashboard = await AuditApiService.getAuditDashboard({ per_project_limit: 30 })
      const list = Array.isArray(dashboard?.projects) ? dashboard.projects : []
      const sortedRows = buildAuditDashboardRows(
        list,
        normalizeAuditType,
        persistedAuditTypeBySession
      )
      setProjects(sortedRows)
    } catch (err) {
      console.error("Error loading projects:", err)
      setProjects([])
    } finally {
      setIsProjectsLoading(false)
      hasLoadedProjectsOnceRef.current = true
    }
  }, [normalizeAuditType])

  // Load projects on component mount
  useEffect(() => {
    void loadProjects()
  }, [loadProjects])

  useEffect(() => {
    if (isOpenedInNewTab && initialProjectId) {
      const projectId = parseInt(initialProjectId)
      const project = projects.find(p => p.id === projectId)
      if (project) {
        setSelectedProject(project)
      }
    }
  }, [isOpenedInNewTab, initialProjectId, projects])
  
  // Load project if projectId is provided in URL
  useEffect(() => {
    if (initialProjectId && projects.length > 0) {
      const projectId = parseInt(initialProjectId)
      const project = projects.find(p => p.id === projectId)
      if (project) {
        setSelectedProject(project)
      }
    }
    
    // If depth is provided in URL (from new tab), use it
    if (initialDepth) {
      setAuditDepth(initialDepth)
      console.log('📊 Depth loaded from URL:', initialDepth)
    }
  }, [projects, initialProjectId, initialDepth])

  // Restore in-progress (or just-finished) audit when returning to bare /audit after navigating away
  useEffect(() => {
    if (hasRestoredFromStorageRef.current) return
    if (isOpenedInNewTab && initialAuditSessionId) return
    if (initialAuditSessionId || initialAuditId) return

    const stored = readActiveAuditSession()
    if (!stored?.auditSessionId) return

    // Only mark restored once we actually have a stored session.
    hasRestoredFromStorageRef.current = true

    const completedStatuses = [
      "COMPLETED",
      "PASS",
      "WARN",
      "FAIL",
      "POOR",
      "EXCELLENT",
      "GOOD",
      "FAIR",
      "CRITICAL",
    ]

    hasCheckedInitialAuditStatusRef.current = true

    ;(async () => {
      // Optimistically restore UI immediately so we don't flash the dashboard while awaiting the backend.
      setCurrentAuditId(stored.auditId ?? null)
      setCurrentAuditSessionId(stored.auditSessionId)
      setAuditDepth(stored.auditDepth)
      setChosenAuditType((stored.auditType as AuditType) || "adobe_launch")
      hasSwitchedToResultsRef.current = false
      setView("loading")
      navigate(`/audit?${buildAuditPageSearchParams(stored)}`, { replace: true })

      try {
        const audit = await AuditApiService.getAuditBySessionId(stored.auditSessionId)
        const status = (audit?.overall_status ?? "").toUpperCase()

        if (status === "CANCELLED" || status === "FAILED") {
          clearActiveAuditSession()
          setView("dashboard")
          setSelectedProject(null)
          setCurrentAuditId(null)
          setCurrentAuditSessionId(null)
          navigate("/audit", { replace: true })
          return
        }

        if (audit && completedStatuses.includes(status)) {
          clearActiveAuditSession()
          if (audit.id) setCurrentAuditId(audit.id)
          setCurrentAuditSessionId(stored.auditSessionId)
          setAuditDepth(stored.auditDepth)
          setChosenAuditType((stored.auditType as AuditType) || "adobe_launch")
          const synced: Parameters<typeof buildAuditPageSearchParams>[0] = {
            ...stored,
            auditId: audit.id ?? stored.auditId,
          }
          navigate(`/audit?${buildAuditPageSearchParams(synced)}&skipLoading=true`, { replace: true })
          switchToResultsOnce(audit.id ?? null)
          return
        }

        // Still running; if backend has an audit id, keep it in state.
        if (audit?.id) {
          setCurrentAuditId(audit.id)
        }
      } catch {
        // If backend lookup fails temporarily, keep showing loading view using stored session id.
      }
    })()
  }, [
    isOpenedInNewTab,
    initialAuditSessionId,
    initialAuditId,
    navigate,
    switchToResultsOnce,
  ])

  // Check audit status when opened from new tab (e.g., via eye icon) to skip loading if already completed
  useEffect(() => {
    if (isOpenedInNewTab && initialAuditSessionId && !hasCheckedInitialAuditStatusRef.current) {
      hasCheckedInitialAuditStatusRef.current = true

      // If skipLoading is true, we already know it's completed, just set the IDs and go to results
      if (skipLoading) {
        if (initialAuditId) {
          setCurrentAuditId(parseInt(initialAuditId))
        }
        setCurrentAuditSessionId(initialAuditSessionId)
        switchToResultsOnce(initialAuditId ? parseInt(initialAuditId) : null)
        return
      }
      
      // Otherwise, check audit status
      setIsCheckingAuditStatus(true)
      
      // Check if audit is already completed
      const checkAuditStatus = async () => {
        try {
          // Define completed statuses
          const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]
          
          let audit: any = null
          let isCompleted = false
          
          // If we have auditId, try to get audit by ID first (faster)
          if (initialAuditId) {
            try {
              audit = await AuditApiService.getAuditById(parseInt(initialAuditId))
              if (audit) {
                isCompleted = audit.overall_status && completedStatuses.includes(audit.overall_status.toUpperCase())
              }
            } catch (err) {
              // Fallback to session ID if ID lookup fails
              console.log('Could not fetch audit by ID, trying session ID...')
            }
          }
          
          // If we don't have audit yet, fetch by session ID
          if (!audit) {
            audit = await AuditApiService.getAuditBySessionId(initialAuditSessionId)
            if (audit) {
              isCompleted = audit.overall_status && completedStatuses.includes(audit.overall_status.toUpperCase())
            }
          }
          
          if (isCompleted) {
            // Audit is completed, go directly to results view
            if (audit.id) {
              setCurrentAuditId(audit.id)
            }
            setCurrentAuditSessionId(initialAuditSessionId)
            switchToResultsOnce(audit?.id ?? null)
          } else {
            // Audit is still in progress, show loading view
            if (audit?.id) {
              setCurrentAuditId(audit.id)
            }
            setCurrentAuditSessionId(initialAuditSessionId)
            setView("loading")
          }
        } catch (error) {
          console.error('Error checking audit status:', error)
          // On error, default to loading view
          setCurrentAuditSessionId(initialAuditSessionId)
          if (initialAuditId) {
            setCurrentAuditId(parseInt(initialAuditId))
          }
          setView("loading")
        } finally {
          setIsCheckingAuditStatus(false)
        }
      }
      
      checkAuditStatus()
    }
  }, [isOpenedInNewTab, initialAuditSessionId, initialAuditId, skipLoading, switchToResultsOnce])

  // Auto-show results if auditId or auditSessionId is in URL (for saved audit results)
  useEffect(() => {
    if ((initialAuditId || initialAuditSessionId) && !isOpenedInNewTab && view === "dashboard") {
      // If we have auditId or auditSessionId in URL and we're not in a new tab, show results
      if (initialAuditId) {
        setCurrentAuditId(parseInt(initialAuditId))
      }
      if (initialAuditSessionId) {
        setCurrentAuditSessionId(initialAuditSessionId)
      }
      // Switch to results view after a brief delay to ensure state is set
      setTimeout(() => {
        switchToResultsOnce(initialAuditId ? parseInt(initialAuditId) : null)
      }, 100)
    }
  }, [initialAuditId, initialAuditSessionId, isOpenedInNewTab, view, switchToResultsOnce])

  // After GTM OAuth, sync audit ids and project (dialog opens inside AuditResults).
  useEffect(() => {
    if (!shouldResumeGtmConnect) return
    if (initialAuditId) {
      setCurrentAuditId(Number.parseInt(initialAuditId, 10))
    }
    if (initialAuditSessionId) {
      setCurrentAuditSessionId(initialAuditSessionId)
    }
    const oauthProjectId = peekGtmOAuthResumeProjectId()
    if (oauthProjectId && projects.length > 0) {
      const project = projects.find((p) => p.id === oauthProjectId)
      if (project) {
        setSelectedProject(project)
      }
    }
    if (hasAuditContextInUrl) {
      switchToResultsOnce(initialAuditId ? Number.parseInt(initialAuditId, 10) : null)
    }
  }, [
    shouldResumeGtmConnect,
    hasAuditContextInUrl,
    initialAuditId,
    initialAuditSessionId,
    projects,
    switchToResultsOnce,
  ])

  const resolvedProjectId =
    selectedProject?.id ??
    (initialProjectId ? Number.parseInt(initialProjectId, 10) : undefined) ??
    peekGtmOAuthResumeProjectId() ??
    undefined
  
  const inProgressSessionIds = useMemo(
    () => collectInProgressAuditSessionIds(projects),
    [projects]
  )

  // Poll only active audit sessions; reload the dashboard once a run finishes.
  useEffect(() => {
    if (inProgressSessionIds.length === 0) {
      return
    }

    let cancelled = false

    const pollInProgressSessions = async () => {
      for (const sessionId of inProgressSessionIds) {
        if (cancelled) {
          return
        }
        try {
          const audit = await AuditApiService.getAuditBySessionId(sessionId)
          const status = audit.overall_status || audit.status
          if (isAuditRunFinished(status)) {
            await loadProjects()
            return
          }
        } catch (pollError) {
          console.warn(`Audit session poll failed for ${sessionId}`, pollError)
        }
      }
    }

    const interval = setInterval(() => {
      void pollInProgressSessions()
    }, 5000)

    void pollInProgressSessions()

    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [inProgressSessionIds, loadProjects])

  const handleStartAudit = async (
    projectName?: string,
    url?: string,
    options?: { preferredAuditType?: AuditType }
  ) => {
    // If a specific project name is provided, find project and show depth dialog
    if (projectName && Array.isArray(projects) && projects.length > 0) {
      const project = projects.find(p => p.title === projectName || p.project_name === projectName)
      if (project) {
        // If a URL is provided (for Dev/Test URLs), use it instead of production URL
        if (url) {
          setSelectedProject({ ...project, project_domain_url: url })
        } else {
          setSelectedProject(project)
        }
        // If previous audit for this project was URL-list based, show URL list dialog for re-audit.
        let syncedAuditTypesFromPriorSession = false
        try {
          const projectAudits = await AuditApiService.getProjectAudits(project.id, { limit: 30, offset: 0 })
          const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
          const priorAuditTypes = collectAuditTypesFromAuditHistory(audits)
          const latestWithSession = audits.find((a: any) => !!a.audit_session_id)
          const latestSessionId = latestWithSession?.audit_session_id || project.latest_audit_session_id
          if (latestSessionId) {
            const latestAudit = await AuditApiService.getAuditBySessionId(latestSessionId)
            const requestedUrls = Array.isArray((latestAudit as any)?.technical_details?.requested_urls)
              ? (latestAudit as any).technical_details.requested_urls.map((u: unknown) => String(u || "").trim()).filter(Boolean)
              : []
            const sessionPreferredType =
              normalizeAuditTypeValue((latestAudit as any)?.technical_details?.audit_type) ||
              normalizeAuditTypeValue((latestAudit as any)?.analytics_tool) ||
              undefined
            const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
              id: project.id,
              project_analytics_tool:
                (latestAudit as any)?.analytics_tool || project?.project_analytics_tool,
              project_detected_tools: project?.project_detected_tools,
              preferredAuditType: options?.preferredAuditType || sessionPreferredType,
              priorAuditTypes,
            })
            if (requestedUrls.length > 0) {
              setReAuditType(alignedReAuditType)
              setReAuditAllowedTypes(resolvedAllowedTypes)
              setReAuditUrls(requestedUrls.slice(0, 25))
              setUrlListDialogContext("reaudit")
              setShowUrlListDialog(true)
              syncedAuditTypesFromPriorSession = true
              return
            }
            setReAuditType(alignedReAuditType)
            setReAuditAllowedTypes(resolvedAllowedTypes)
            syncedAuditTypesFromPriorSession = true
          } else if (priorAuditTypes.length > 0) {
            const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
              id: project.id,
              project_analytics_tool: project?.project_analytics_tool,
              project_detected_tools: project?.project_detected_tools,
              preferredAuditType: options?.preferredAuditType,
              priorAuditTypes,
            })
            setReAuditType(alignedReAuditType)
            setReAuditAllowedTypes(resolvedAllowedTypes)
            syncedAuditTypesFromPriorSession = true
          }
        } catch (err) {
          console.log("Could not resolve previous URL list for re-audit; falling back to depth dialog.", err)
        }

        if (!syncedAuditTypesFromPriorSession) {
          const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
            id: project.id,
            project_analytics_tool: project?.project_analytics_tool,
            project_detected_tools: project?.project_detected_tools,
            preferredAuditType: options?.preferredAuditType,
          })
          setReAuditType(alignedReAuditType)
          setReAuditAllowedTypes(resolvedAllowedTypes)
        }

        // Same Configure diagnosis wizard as the diagnostic flow (platform → interactions → depth).
        setShowDepthDialog(true)
        return
      }
    }
    
    // Otherwise, show project selection dialog
    if (!Array.isArray(projects) || projects.length === 0) {
      console.error("No projects available for audit")
      return
    }
    
    setShowProjectDialog(true)
  }

  const handleProjectSelected = (project: any) => {
    setSelectedProject(project)
    setShowProjectDialog(false)
    const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
      id: project.id,
      project_analytics_tool: project?.project_analytics_tool,
      project_detected_tools: project?.project_detected_tools,
    })
    setReAuditType(alignedReAuditType)
    setReAuditAllowedTypes(resolvedAllowedTypes)
    setShowDepthDialog(true)
  }

  const getAuditTypeLabel = (auditType: AuditType): string => {
    if (auditType === "gtm") return "Google Tag Manager (GTM)"
    if (auditType === "aep_websdk") return "AEP Web SDK"
    return "Adobe Launch"
  }

  const doRunAudit = async (
    depth: string,
    auditType: AuditType,
    interactionScope?: string[],
    showInfrastructureIssues = true,
    discoveryMode: "off" | "inventory_only" | "prescriptive" = "off"
  ) => {
    if (!selectedProject) return

    try {
      const cleanDepth = String(depth).trim()
      // Map frontend AuditType to backend audit_type expected by API
      // 'adobe_launch' -> 'launch', 'gtm' -> 'gtm', 'aep_websdk' -> 'aep_websdk'
      const cleanAuditType =
        auditType === "adobe_launch" ? "launch" : auditType
      const auditUrl = selectedProject.project_domain_url || selectedProject.project_url || "https://example.com"

      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedProject.id,
        url: auditUrl,
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: cleanDepth,
        audit_type: cleanAuditType,
        interaction_scope: interactionScope && interactionScope.length > 0 ? interactionScope : undefined,
        show_infrastructure_issues: showInfrastructureIssues,
        discovery_mode: discoveryMode !== "off" ? discoveryMode : undefined,
      })

      if (result.audit_id) {
        setCurrentAuditId(result.audit_id)
      }
      if (result.audit_session_id) {
        setCurrentAuditSessionId(result.audit_session_id)
      }

      if (result.audit_session_id) {
        saveAuditTypeForSession(result.audit_session_id, auditType)
        saveActiveAuditSession({
          auditSessionId: result.audit_session_id,
          auditId: result.audit_id ?? null,
          projectId: selectedProject.id,
          auditDepth: cleanDepth,
          auditType: String(auditType),
          interactionScope,
          showInfrastructureIssues,
        })
      }
      
      // Refresh projects list to show "In Progress" status.
      // The backend creates the audit record immediately with "RUNNING" status.
      void loadProjects()
      setChosenAuditType(auditType)
      hasSwitchedToResultsRef.current = false
      setView("loading")
      const auditPageUrl =
        `/audit?fromNewTab=true&projectId=${selectedProject.id}` +
        `&auditId=${result.audit_id ?? ''}` +
        `&auditSessionId=${result.audit_session_id ?? ''}` +
        `&auditDepth=${encodeURIComponent(cleanDepth)}` +
        `&auditType=${encodeURIComponent(auditType)}` +
        (interactionScope && interactionScope.length > 0
          ? `&interactionScope=${encodeURIComponent(interactionScope.join(","))}`
          : "")
      navigate(auditPageUrl)
    } catch (err) {
      console.error("Error running audit:", err)
      alert("Failed to start audit. Please try again.")
    }
  }

  const doRunUrlListAudit = async (
    urls: string[],
    auditType: AuditType,
    auditDepth: "single" | "10" | "25" | "50" | "100" | "all" | "entire" = "single",
    interactionScope?: string[],
    showInfrastructureIssues = true,
    discoveryMode: "off" | "inventory_only" | "prescriptive" = "off"
  ) => {
    if (!selectedProject || urls.length === 0) return
    try {
      const cleanAuditType = auditType === "adobe_launch" ? "launch" : auditType
      const cleanAuditDepth = auditDepth === "entire" ? "all" : auditDepth
      const auditUrl = selectedProject.project_domain_url || selectedProject.project_url || "https://example.com"
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedProject.id,
        url: auditUrl,
        urls,
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: cleanAuditDepth,
        audit_type: cleanAuditType,
        interaction_scope: interactionScope && interactionScope.length > 0 ? interactionScope : undefined,
        show_infrastructure_issues: showInfrastructureIssues,
        discovery_mode: discoveryMode !== "off" ? discoveryMode : undefined,
      })

      if (result.audit_id) setCurrentAuditId(result.audit_id)
      if (result.audit_session_id) setCurrentAuditSessionId(result.audit_session_id)

      if (result.audit_session_id) {
        saveAuditTypeForSession(result.audit_session_id, auditType)
        saveActiveAuditSession({
          auditSessionId: result.audit_session_id,
          auditId: result.audit_id ?? null,
          projectId: selectedProject.id,
          auditDepth: cleanAuditDepth,
          auditType: String(auditType),
          interactionScope,
          showInfrastructureIssues,
        })
      }

      void loadProjects()
      setChosenAuditType(auditType)
      hasSwitchedToResultsRef.current = false
      setView("loading")
      const auditPageUrl =
        `/audit?fromNewTab=true&projectId=${selectedProject.id}` +
        `&auditId=${result.audit_id ?? ""}` +
        `&auditSessionId=${result.audit_session_id ?? ""}` +
        `&auditDepth=${encodeURIComponent(cleanAuditDepth)}` +
        `&auditType=${encodeURIComponent(auditType)}` +
        `&manualUrlCount=${encodeURIComponent(String(urls.length))}` +
        (interactionScope && interactionScope.length > 0
          ? `&interactionScope=${encodeURIComponent(interactionScope.join(","))}`
          : "")
      navigate(auditPageUrl)
    } catch (err) {
      console.error("Error running URL-list re-audit:", err)
      alert("Failed to start URL-list re-audit. Please try again.")
    }
  }

  const handleDepthConfirm = async (payload: AuditDepthConfirmPayload) => {
    if (!selectedProject) return
    setAuditDepth(payload.depth)
    setShowDepthDialog(false)
    setDiagnosisInteractionScope(payload.interactionScope)

    const auditType = payload.auditType as AuditType
    setReAuditType(auditType)

    const analyticsTool = resolveProjectAnalyticsToolFromSelection({
      selectedToolIds: payload.selectedToolIds,
      auditType: payload.auditType,
    })
    if (analyticsTool && selectedProject.id) {
      try {
        await persistProjectSelectedTool(selectedProject.id, analyticsTool)
        setSelectedProject({ ...selectedProject, project_analytics_tool: analyticsTool })
        void loadProjects()
      } catch (error) {
        if (handleConflict(error)) {
          setShowDepthDialog(true)
          return
        }
        console.warn("Failed to persist selected analytics tool:", error)
      }
    }

    if (payload.depth === "manual_entry" && payload.urls && payload.urls.length > 0) {
      await doRunUrlListAudit(
        payload.urls,
        auditType,
        "single",
        payload.interactionScope,
        payload.showInfrastructureIssues,
        payload.discoveryMode || "off"
      )
      return
    }

    const cleanDepth = String(payload.depth).trim()

    await doRunAudit(
      cleanDepth,
      auditType,
      payload.interactionScope,
      payload.showInfrastructureIssues,
      payload.discoveryMode || "off"
    )
  }

  const handleLauncherConfirm = (auditType: AuditType) => {
    setReAuditType(auditType)
    setChosenAuditType(auditType)
    setShowLauncherDialog(false)
    setShowDepthDialog(true)
  }

  const handleBackToDashboard = () => {
    // Always return to the audit module dashboard (/audit), not the app home dashboard (/).
    hasSwitchedToResultsRef.current = false
    hasCheckedInitialAuditStatusRef.current = false
    setIsLiveResults(false)
    setView("dashboard")
    setCurrentAuditId(null)
    setCurrentAuditSessionId(null)
    clearActiveAuditSession()
    navigate("/audit", { replace: true })
    void loadProjects()
  }

  const handleCompletionNavigation = useCallback(
    (finalAuditId?: number | null) => {
      // Audit finished: this is no longer a "live" partial view.
      setIsLiveResults(false)
      switchToResultsOnce(finalAuditId ?? null)
      void loadProjects()
    },
    [switchToResultsOnce, loadProjects]
  )

  // "Live Result" from the progress page: open the Results page while the audit keeps
  // running. Keep the active session so the user can go back to progress, and don't trip
  // the one-shot completion guard.
  const handleViewLiveResults = useCallback(() => {
    setIsLiveResults(true)
    setView("results")
  }, [])

  // Back from a live Results view returns to the progress page (audit still running).
  const handleBackToProgress = useCallback(() => {
    setIsLiveResults(false)
    setView("loading")
  }, [])

  // Transition to results view when status polling detects completion
  const handleAuditCompleted = useCallback(async () => {
    let finalAuditId = currentAuditId
    
    // Try to get the audit ID from the session ID before switching to results
    if (currentAuditSessionId && !currentAuditId) {
      try {
        const audit = await AuditApiService.getAuditBySessionId(currentAuditSessionId)
        if (audit?.id) {
          console.log('Fetched audit ID from session:', audit.id)
          finalAuditId = audit.id
          setCurrentAuditId(audit.id)
        } else {
          console.warn('Audit completed but no audit ID found, using session ID only')
        }
      } catch (error) {
        console.log('Could not fetch audit ID, proceeding to results with session ID:', error)
      }
    }
    
    // Always show audit results after completion.
    if (finalAuditId || currentAuditSessionId) {
      console.log('Switching to results view. AuditId:', finalAuditId, 'SessionId:', currentAuditSessionId)
      handleCompletionNavigation(finalAuditId)
    } else {
      console.error('Cannot switch to results: missing both auditId and auditSessionId')
    }
  }, [currentAuditId, currentAuditSessionId, handleCompletionNavigation])
  
  useAuditStatusPolling(view, currentAuditSessionId, handleAuditCompleted)
  
  // WebSocket completion handling for loading view
  useEffect(() => {
    if (view !== 'loading' || !currentAuditSessionId) return

    const handleWebSocketComplete = (finalResults: any) => {
      console.log('WebSocket audit completed in AuditPage:', finalResults)
      // Update auditId if provided in WebSocket message
      if (finalResults?.audit_id && finalResults.audit_id !== currentAuditId) {
        setCurrentAuditId(finalResults.audit_id)
      }
      handleCompletionNavigation(finalResults?.audit_id ?? currentAuditId)
    }

    auditWebSocket.onComplete(handleWebSocketComplete)
    auditWebSocket.connect(currentAuditSessionId)

    return () => {
      auditWebSocket.disconnect()
    }
  }, [view, currentAuditSessionId, currentAuditId, handleCompletionNavigation])
  
  // Listen for completion and cancellation messages from audit loading component
  useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (event.data?.type === 'audit_completed' && event.data?.progress === 100) {
        console.log('Received audit completion message, transitioning to results')
        // Update auditId if provided in the message
        if (event.data?.auditId && event.data.auditId !== currentAuditId) {
          setCurrentAuditId(event.data.auditId)
        }
        handleCompletionNavigation(event.data?.auditId ?? currentAuditId)
      } else if (event.data?.type === 'audit_cancelled') {
        console.log('Received audit cancellation message, returning to audit dashboard')
        clearActiveAuditSession()
        setView("dashboard")
        setSelectedProject(null)
        setCurrentAuditId(null)
        setCurrentAuditSessionId(null)
        navigate("/audit", { replace: true })
        loadProjects()
      }
    }
    
    const handleCustomEvent = (event: CustomEvent) => {
      if (event.detail?.progress === 100) {
        console.log('Received audit completion custom event, transitioning to results')
        // Update auditId if provided in the event
        if (event.detail?.auditId && event.detail.auditId !== currentAuditId) {
          setCurrentAuditId(event.detail.auditId)
        }
        handleCompletionNavigation(event.detail?.auditId ?? currentAuditId)
      }
    }
    
    const handleCancellationEvent = (event: CustomEvent) => {
      if (event.detail?.auditSessionId) {
        console.log('Received audit cancellation custom event, returning to audit dashboard')
        clearActiveAuditSession()
        setView("dashboard")
        setSelectedProject(null)
        setCurrentAuditId(null)
        setCurrentAuditSessionId(null)
        navigate("/audit", { replace: true })
        loadProjects()
      }
    }
    
    window.addEventListener('message', handleMessage)
    window.addEventListener('auditCompleted', handleCustomEvent as EventListener)
    window.addEventListener('auditCancelled', handleCancellationEvent as EventListener)
    
    return () => {
      window.removeEventListener('message', handleMessage)
      window.removeEventListener('auditCompleted', handleCustomEvent as EventListener)
      window.removeEventListener('auditCancelled', handleCancellationEvent as EventListener)
    }
  }, [currentAuditId, handleCompletionNavigation, loadProjects])

  return (
    <div className="flex min-h-full">
      <main className="flex-1 overflow-x-hidden">
               {view === "dashboard" && (
                 <AuditDashboard 
                   onStartAudit={handleStartAudit} 
                   projectId={selectedProject?.id}
                   projectName={selectedProject?.title}
                   projects={projects}
                   isLoading={isProjectsLoading}
                   onProjectRefresh={loadProjects}
                 />
               )}
        {view === "checking" && (
          <div className="flex min-h-screen items-center justify-center p-8">
            <div className="text-center">
              <h2 className="text-xl font-semibold text-gray-900">Loading audit...</h2>
              <p className="mt-2 text-sm text-gray-600">Checking latest audit status</p>
            </div>
          </div>
        )}
        {view === "loading" && (
          <AuditLoading
            depth={auditDepth}
            auditSessionId={currentAuditSessionId || undefined}
            auditId={currentAuditId || undefined}
            onViewLiveResults={currentAuditSessionId ? handleViewLiveResults : undefined}
          />
        )}
        {view === "results" && (
          <AuditResults
            onBack={isLiveResults ? handleBackToProgress : handleBackToDashboard}
            auditId={currentAuditId || undefined}
            auditSessionId={currentAuditSessionId || undefined}
            projectId={resolvedProjectId}
            isLive={isLiveResults}
            onRunFinished={handleCompletionNavigation}
          />
        )}
      </main>

      <AuditDepthDialog
        open={showDepthDialog}
        onClose={() => setShowDepthDialog(false)}
        onConfirm={handleDepthConfirm}
        projectName={selectedProject?.title || selectedProject?.project_name}
        projectId={selectedProject?.id}
        defaultAuditType={reAuditType}
        allowedAuditTypes={reAuditAllowedTypes}
        detectedToolsRaw={selectedProject?.project_detected_tools}
        projectAnalyticsTool={selectedProject?.project_analytics_tool}
        initialInteractionScope={diagnosisInteractionScope}
        startStep={1}
        baseUrl={selectedProject?.project_domain_url || selectedProject?.project_url || ""}
        allowAnyDomain={canAuditAnySiteUser}
        maxManualUrls={100}
      />

      <UrlListAuditDialog
        open={showUrlListDialog}
        onClose={() => {
          setShowUrlListDialog(false)
          setUrlListFromWizard(false)
          setReAuditUrls([])
          setUrlListDialogContext("reaudit")
        }}
        onConfirm={(urls, selectedType, selectedDepth, interactionScope) => {
          const fromWizard = urlListFromWizard
          const wizardInfra = pendingWizardInfra
          setShowUrlListDialog(false)
          setUrlListFromWizard(false)
          setUrlListDialogContext("reaudit")
          if (interactionScope?.length) {
            setDiagnosisInteractionScope(interactionScope)
          }
          doRunUrlListAudit(
            urls,
            selectedType || reAuditType,
            selectedDepth || "single",
            interactionScope,
            fromWizard ? wizardInfra : true
          )
        }}
        baseUrl={selectedProject?.project_domain_url || selectedProject?.project_url || "https://example.com"}
        maxUrls={100}
        initialUrls={reAuditUrls}
        readOnlyList={reAuditUrls.length > 0}
        auditTypeLabel={
          urlListFromWizard || reAuditUrls.length > 0 ? getAuditTypeLabel(reAuditType) : undefined
        }
        allowAuditTypeSelection={!urlListFromWizard && reAuditUrls.length > 0}
        defaultAuditType={reAuditType}
        allowedAuditTypes={reAuditAllowedTypes}
        listContext={urlListDialogContext}
        manualEntryOnly={urlListFromWizard}
        allowAnyDomain={canAuditAnySiteUser}
        projectId={selectedProject?.id}
        interactionScope={diagnosisInteractionScope}
        onInteractionScopeChange={setDiagnosisInteractionScope}
        hideInteractionPicker={urlListFromWizard}
        dialogTitle={urlListFromWizard ? "Manual URL entry" : "URL List Audit"}
      />

      <LauncherChoiceDialog
        open={showLauncherDialog}
        onClose={() => {
          setShowLauncherDialog(false)
          setPendingDepth(null)
          setLauncherDetection(null)
        }}
        detected={launcherDetection}
        detecting={detectingLauncher}
        onConfirm={handleLauncherConfirm}
      />

      <ProjectSelectionDialog
        open={showProjectDialog}
        onClose={() => setShowProjectDialog(false)}
        onConfirm={handleProjectSelected}
        projects={Array.from(new Map(projects.map((p: any) => [p.id, p])).values())}
      />

      {duplicateProjectDialog}
    </div>
  )
}

// Poll real-time audit status while in loading view and switch to results when completed
// Placed after component to keep the main render clean
function useAuditStatusPolling(
  view: string,
  auditSessionId: string | null,
  onCompleted: () => void
): void {
  // Helper: Check if audit is completed
  const checkAuditCompletion = (audit: any, completedStatuses: string[]): boolean => {
    if (!audit) return false
    
    if (audit.overall_status && completedStatuses.includes(audit.overall_status)) {
      console.log('Audit completed - detected via audit record:', audit.overall_status)
      return true
    }
    
    if ((audit as any).status && completedStatuses.includes((audit as any).status)) {
      console.log('Audit completed - detected via status field:', (audit as any).status)
      return true
    }
    
    return false
  }

  // Helper: Check status endpoint for completion
  const checkStatusCompletion = (status: any, completedStatuses: string[]): boolean => {
    if (!status) return false
    
    const isCompleted = status?.status === 'COMPLETED' || 
                       completedStatuses.includes(status?.status) ||
                       (status?.progress_percentage === 100 && status?.status !== 'RUNNING')
    
    if (isCompleted) {
      console.log('Audit completed via status endpoint:', status)
      return true
    }
    
    return false
  }

  // Helper: Handle polling error with fallback
  const handlePollError = async (
    error: any,
    auditSessionId: string,
    completedStatuses: string[],
    active: boolean,
    onCompleted: () => void,
    backoffMs: number
  ): Promise<number> => {
    console.error('Error polling audit status:', error)
    
    // Fallback: try to get audit by session ID one more time
    try {
      const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
      if (audit && active) {
        if (checkAuditCompletion(audit, completedStatuses)) {
          console.log('Audit completed via fallback check:', audit)
          onCompleted()
          return 0 // Signal to stop polling
        }
      }
    } catch (auditError) {
      console.log('Audit not found yet, continuing to poll...', auditError)
    }
    
    // Slower backoff for errors
    return Math.min(backoffMs * 1.5, 15000)
  }

  useEffect(() => {
    if (view !== 'loading' || !auditSessionId) return

    let active = true
    let timer: any = null
    let backoffMs = 800
    let disableStatusEndpoint = false

    // Define completed statuses that indicate audit is finished
    const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]
    
    const poll = async () => {
      try {
        // First, try to get the audit directly to check overall_status
        try {
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (audit && active) {
            if (checkAuditCompletion(audit, completedStatuses)) {
              onCompleted()
              return
            }
          }
        } catch (auditError) {
          console.log('Audit record not found yet, checking status endpoint...')
        }
        
        // Also check the status endpoint as a fallback
        const status = await AuditApiService.getAuditStatus(auditSessionId)
        if (!active) return
        
        console.log('Polling audit status:', status)
        
        if (checkStatusCompletion(status, completedStatuses)) {
          onCompleted()
          return
        }
        
        console.log('Audit still running:', status)
        
      } catch (e: any) {
        const newBackoff = await handlePollError(e, auditSessionId, completedStatuses, active, onCompleted, backoffMs)
        if (newBackoff === 0) return // Stop polling if completed
        backoffMs = newBackoff
      }
      
      // Continue polling with a tighter backoff so completion is detected faster.
      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 1.2, 2500)
    }

    // Start polling almost immediately so completed audits switch to results quickly.
    timer = setTimeout(poll, 300)

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, auditSessionId, onCompleted])
}

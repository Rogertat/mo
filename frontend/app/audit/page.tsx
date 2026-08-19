"use client"

import { useState, useEffect, useCallback, useRef, useMemo } from "react"
import { useSearchParams, useNavigate } from "react-router-dom"
import { AuditDashboard } from "@/components/audit-dashboard"
import { AuditLoading } from "@/components/audit-loading"
import { AuditResults } from "@/components/audit-results-real"
import { MultiPlatformAuditResults } from "@/components/multi-platform-audit-results"
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog"
import { ProjectSelectionDialog } from "@/components/project-selection-dialog"
import { auditWebSocket } from "@/services/audit-websocket"
import { asString, firstString } from "@/lib/as-string"
import {
  AuditApiService,
  resolveDiscoveryModeForApi,
  type AuditDashboardProject,
  type AuditType,
} from "@/lib/audit-api"
import {
  saveActiveAuditSession,
  readActiveAuditSession,
  clearActiveAuditSession,
  buildAuditPageSearchParams,
  sessionsToStoredPayload,
  shouldRetainActiveAuditSession,
} from "@/lib/active-audit-session"
import {
  buildMultiPlatformAuditPageUrl,
  mapGroupLookupToSessions,
  mapStoredSessionsToAuditSessionMap,
  findLegacySiblingSessions,
  startAnalyticsPresenceAudit,
  type AuditRunStartResult,
  type AuditSessionMap,
} from "@/lib/audit-multi-platform"
import { buildAuditDashboardRows } from "@/lib/audit-dashboard-rows"
import { ProjectsApi } from "@/lib/api/projects-api"
import {
  collectInProgressAuditSessionIds,
  isAuditLivePartial,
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
import { playCompletionSound } from "@/lib/play-completion-sound"

function normalizeProjectProductionUrl(project: {
  project_domain_url?: string
  project_url?: string
}): string | null {
  const raw = firstString(project.project_domain_url, project.project_url)
  if (!raw) return null
  const withScheme = raw.startsWith("http://") || raw.startsWith("https://") ? raw : `https://${raw}`
  try {
    new URL(withScheme)
    return withScheme
  } catch {
    return null
  }
}

function buildInitialSessionsFromUrl(
  auditSessionId: string | null,
  auditId: string | null,
  auditType: AuditType | null
): AuditSessionMap {
  if (!auditSessionId || !auditId || !auditType) return {}
  const parsedAuditId = Number.parseInt(auditId, 10)
  if (!Number.isFinite(parsedAuditId)) return {}
  return {
    [auditType]: {
      sessionId: auditSessionId,
      auditId: parsedAuditId,
    },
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
  const initialAuditGroupId = searchParams.get("auditGroupId")
  const initialActivePlatform = searchParams.get("activePlatform")
  const hasAuditContextInUrl = Boolean(
    initialAuditId || initialAuditSessionId || initialAuditGroupId
  )

  let initialView: "dashboard" | "checking" | "loading" | "results" = "dashboard"
  if (isOpenedInNewTab && hasAuditContextInUrl) {
    initialView = skipLoading ? "results" : "checking"
  } else if (shouldResumeGtmConnect && hasAuditContextInUrl) {
    initialView = "results"
  }
  const [view, setView] = useState<"dashboard" | "checking" | "loading" | "results">(
    initialView
  )
  const [, setIsCheckingAuditStatus] = useState(false)
  // True when the user opened the Results page via "Live Result" while the audit is still running.
  const [isLiveResults, setIsLiveResults] = useState(false)
  const [selectedProject, setSelectedProject] = useState<any>(null)
  const [showProjectDialog, setShowProjectDialog] = useState(false)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [wizardInitialManualUrls, setWizardInitialManualUrls] = useState<string[]>([])
  const [wizardInitialDepth, setWizardInitialDepth] = useState<string | undefined>(undefined)
  const [reAuditType, setReAuditType] = useState<AuditType>("adobe_launch")
  const [reAuditAllowedTypes, setReAuditAllowedTypes] = useState<AuditType[]>(["adobe_launch"])
  const [diagnosisInteractionScope, setDiagnosisInteractionScope] = useState<string[]>(() => {
    const fromUrl = searchParams.get("interactionScope")
    if (fromUrl) {
      return fromUrl.split(",").map((v) => v.trim()).filter(Boolean)
    }
    return readActiveAuditSession()?.interactionScope ?? []
  })
  const [chosenAuditType, setChosenAuditType] = useState<AuditType>(() => {
    return (
      normalizeAuditTypeValue(searchParams.get("auditType") ?? initialActivePlatform) ??
      "adobe_launch"
    )
  })
  const [auditGroupId, setAuditGroupId] = useState<string | null>(initialAuditGroupId)
  const [currentAuditSessions, setCurrentAuditSessions] = useState<AuditSessionMap>(() => {
    const stored = readActiveAuditSession()
    const storedSessions = stored?.sessions
      ? mapStoredSessionsToAuditSessionMap(stored.sessions)
      : {}
    if (Object.keys(storedSessions).length > 1) {
      return storedSessions
    }
    const fromUrl = buildInitialSessionsFromUrl(
      initialAuditSessionId,
      initialAuditId,
      normalizeAuditTypeValue(searchParams.get("auditType") ?? initialActivePlatform)
    )
    if (Object.keys(fromUrl).length > 0) {
      return { ...fromUrl, ...storedSessions }
    }
    return storedSessions
  })
  const [activePlatform, setActivePlatform] = useState<AuditType>(() => {
    return (
      normalizeAuditTypeValue(initialActivePlatform ?? searchParams.get("auditType")) ??
      "adobe_launch"
    )
  })
  const [auditDepth, setAuditDepth] = useState<string>(initialDepth ?? "10") // Use depth from URL if available
  const [currentAuditId, setCurrentAuditId] = useState<number | null>(
    initialAuditId ? parseInt(initialAuditId) : null
  )
  const [currentAuditSessionId, setCurrentAuditSessionId] = useState<string | null>(
    initialAuditSessionId ?? null
  )
  const [projects, setProjects] = useState<any[]>([])
  const [isProjectsLoading, setIsProjectsLoading] = useState(true)
  const hasLoadedProjectsOnceRef = useRef(false)
  const hasCheckedInitialAuditStatusRef = useRef(false)
  const hasSwitchedToResultsRef = useRef(
    shouldResumeGtmConnect && hasAuditContextInUrl
  )
  const hasRestoredFromStorageRef = useRef(false)
  const lastOpenedResultsDeepLinkRef = useRef<string>("")
  const previousViewRef = useRef<typeof view | undefined>(undefined)
  const previousView = previousViewRef.current
  useEffect(() => {
    previousViewRef.current = view
  })
  const canAuditAnySiteUser = canAuditAnySite(getStoredUserRole())
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()

  const AUDIT_TYPE_BY_SESSION_STORAGE_KEY = "audit_type_by_session_id"

  const normalizeAuditType = useCallback((value: unknown): AuditType | "" => {
    return normalizeAuditTypeValue(value) ?? ""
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
    const stored = readActiveAuditSession()
    const multiSessionCount = Math.max(
      Object.keys(currentAuditSessions).length,
      Object.keys(stored?.sessions ?? {}).length
    )
    if (!shouldRetainActiveAuditSession(stored) && !auditGroupId && multiSessionCount <= 1) {
      clearActiveAuditSession()
    }
    if (auditId && auditId !== currentAuditId) {
      setCurrentAuditId(auditId)
    }
    setView("results")
  }, [currentAuditId, auditGroupId, currentAuditSessions])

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

      // Dropdown only needs project fields — use /api/projects, not the heavy audit dashboard.
      const list = await ProjectsApi.getProjects({
        sort: "newest",
        require_domain_url: true,
        require_analytics_tool: true,
      })
      const sortedRows = buildAuditDashboardRows(
        (Array.isArray(list) ? list : []) as unknown as AuditDashboardProject[],
        normalizeAuditType,
        persistedAuditTypeBySession,
        { latestOnly: true }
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
    loadProjects().catch(() => {})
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
    if (isOpenedInNewTab && hasAuditContextInUrl) return
    if (initialAuditSessionId || initialAuditId || initialAuditGroupId) return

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
      "UNKNOWN",
    ]

    hasCheckedInitialAuditStatusRef.current = true

    ;(async () => {
      // Optimistically restore UI immediately so we don't flash the dashboard while awaiting the backend.
      setCurrentAuditId(stored.auditId ?? null)
      setCurrentAuditSessionId(stored.auditSessionId)
      setAuditDepth(stored.auditDepth)
      setChosenAuditType((stored.auditType as AuditType) ?? "adobe_launch")
      setAuditGroupId(stored.auditGroupId ?? null)
      if (stored.sessions) {
        setCurrentAuditSessions(mapStoredSessionsToAuditSessionMap(stored.sessions))
      }
      if (stored.activePlatform) {
        setActivePlatform(stored.activePlatform)
      }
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

        if (audit && !isAuditLivePartial(audit) && completedStatuses.includes(status)) {
          if (shouldRetainActiveAuditSession(stored)) {
            saveActiveAuditSession({
              ...stored,
              auditId: audit.id ?? stored.auditId,
            })
          } else {
            clearActiveAuditSession()
          }
          if (audit.id) setCurrentAuditId(audit.id)
          setCurrentAuditSessionId(stored.auditSessionId)
          setAuditDepth(stored.auditDepth)
          setChosenAuditType((stored.auditType as AuditType) ?? "adobe_launch")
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
    hasAuditContextInUrl,
    initialAuditSessionId,
    initialAuditId,
    initialAuditGroupId,
    navigate,
    switchToResultsOnce,
  ])

  // Legacy multi-platform (/run_audit per platform): restore GTM + Launch tabs.
  useEffect(() => {
    if (Object.keys(currentAuditSessions).length > 1) return
    if (initialAuditGroupId) return

    const urlProjectId = initialProjectId ? Number.parseInt(initialProjectId, 10) : null
    const parsedAuditId = initialAuditId ? Number.parseInt(initialAuditId, 10) : null

    const applyMultiPlatformSessions = (mapped: AuditSessionMap) => {
      if (Object.keys(mapped).length <= 1) return false

      const platformFromUrl =
        normalizeAuditTypeValue(initialActivePlatform ?? searchParams.get("auditType")) ??
        undefined
      const resolvedPlatform =
        platformFromUrl && mapped[platformFromUrl]
          ? platformFromUrl
          : (Object.keys(mapped)[0] as AuditType)

      setCurrentAuditSessions(mapped)
      setActivePlatform(resolvedPlatform)
      setChosenAuditType(resolvedPlatform)
      const slot = mapped[resolvedPlatform]
      if (slot?.sessionId) setCurrentAuditSessionId(slot.sessionId)
      if (slot?.auditId != null) {
        setCurrentAuditId(slot.auditId)
      } else if (parsedAuditId != null && !Number.isNaN(parsedAuditId)) {
        setCurrentAuditId(parsedAuditId)
      }

      if (urlProjectId != null && !Number.isNaN(urlProjectId) && slot?.sessionId) {
        saveActiveAuditSession({
          auditSessionId: slot.sessionId,
          auditId: slot.auditId ?? parsedAuditId ?? null,
          projectId: urlProjectId,
          auditDepth: initialDepth ?? "single",
          auditType: resolvedPlatform,
          sessions: sessionsToStoredPayload(mapped),
          activePlatform: resolvedPlatform,
        })
      }
      return true
    }

    const stored = readActiveAuditSession()
    if (shouldRetainActiveAuditSession(stored) && stored?.sessions) {
      if (
        stored.projectId != null &&
        urlProjectId != null &&
        !Number.isNaN(urlProjectId) &&
        stored.projectId !== urlProjectId
      ) {
        // fall through to API lookup
      } else {
        const mapped = mapStoredSessionsToAuditSessionMap(stored.sessions)
        const urlSession = initialAuditSessionId
        if (
          !urlSession ||
          Object.values(mapped).some((slot) => slot.sessionId === urlSession)
        ) {
          if (applyMultiPlatformSessions(mapped)) return
        }
      }
    }

    if (urlProjectId == null || Number.isNaN(urlProjectId)) return
    if (parsedAuditId == null && !initialAuditSessionId) return

    let cancelled = false
    void AuditApiService.getProjectAudits(urlProjectId, { limit: 30 })
      .then(({ audits }) => {
        if (cancelled) return
        const { sessions } = findLegacySiblingSessions(audits, {
          auditId: parsedAuditId != null && !Number.isNaN(parsedAuditId) ? parsedAuditId : null,
          auditSessionId: initialAuditSessionId,
        })
        applyMultiPlatformSessions(sessions)
      })
      .catch((error) => {
        console.warn("Failed to hydrate legacy multi-platform sessions:", error)
      })

    return () => {
      cancelled = true
    }
  }, [
    currentAuditSessions,
    initialAuditSessionId,
    initialAuditId,
    initialActivePlatform,
    initialProjectId,
    initialAuditGroupId,
    initialDepth,
    searchParams,
  ])

  // Hydrate multi-platform sessions from API when opening a deep link with auditGroupId only.
  useEffect(() => {
    if (!initialAuditGroupId) return
    if (Object.keys(currentAuditSessions).length > 1) return

    let cancelled = false
    void AuditApiService.getAuditsByGroup(initialAuditGroupId)
      .then((group) => {
        if (cancelled) return
        const { sessions, platforms } = mapGroupLookupToSessions(group)
        if (platforms.length === 0) return

        setAuditGroupId(group.audit_group_id)
        setCurrentAuditSessions(sessions)

        const platformFromUrl =
          normalizeAuditTypeValue(initialActivePlatform) ??
          normalizeAuditTypeValue(searchParams.get("auditType")) ??
          platforms[0]
        const resolvedPlatform = platforms.includes(platformFromUrl)
          ? platformFromUrl
          : platforms[0]
        setActivePlatform(resolvedPlatform)

        const primary = sessions[resolvedPlatform] ?? sessions[platforms[0]]
        if (primary?.sessionId) {
          setCurrentAuditSessionId(primary.sessionId)
          setCurrentAuditId(primary.auditId ?? null)
        }
      })
      .catch((error) => {
        console.warn("Failed to hydrate audit group sessions:", error)
      })

    return () => {
      cancelled = true
    }
  }, [
    initialAuditGroupId,
    initialActivePlatform,
    currentAuditSessions,
    searchParams,
  ])

  // Open results whenever eye-click / new-tab query params appear, not once per mount.
  useEffect(() => {
    if (!isOpenedInNewTab || !hasAuditContextInUrl) {
      return
    }

    // Back to Dashboard clears view first; URL params may linger for one render.
    if (
      view === "dashboard" &&
      (previousView === "loading" ||
        previousView === "results" ||
        previousView === "checking")
    ) {
      return
    }

    const resultsDeepLinkKey = [
      initialAuditSessionId ?? "",
      initialAuditId ?? "",
      initialAuditGroupId ?? "",
      skipLoading ? "skip" : "live",
    ].join("|")

    const openedFromDashboard = view === "dashboard"
    const needsInitialOpen =
      !hasCheckedInitialAuditStatusRef.current &&
      (view === "checking" || view === "results")

    if (!openedFromDashboard && !needsInitialOpen) {
      return
    }

    // Re-run when eye-click params change; skip duplicate effect passes for the same URL.
    if (
      openedFromDashboard &&
      hasCheckedInitialAuditStatusRef.current &&
      lastOpenedResultsDeepLinkRef.current === resultsDeepLinkKey
    ) {
      return
    }

    lastOpenedResultsDeepLinkRef.current = resultsDeepLinkKey
    hasCheckedInitialAuditStatusRef.current = true

    if (initialAuditId) {
      const parsedAuditId = parseInt(initialAuditId)
      if (!Number.isNaN(parsedAuditId)) {
        setCurrentAuditId(parsedAuditId)
      }
    }
    if (initialAuditSessionId) {
      setCurrentAuditSessionId(initialAuditSessionId)
    }
    if (initialAuditGroupId) {
      setAuditGroupId(initialAuditGroupId)
    }

    if (skipLoading) {
      switchToResultsOnce(initialAuditId ? parseInt(initialAuditId) : null)
      setView("results")
      return
    }

    // Group-only in-progress deep link: hydrate effect supplies sessions.
    if (!initialAuditSessionId && initialAuditGroupId) {
      setView("loading")
      return
    }

    if (!initialAuditSessionId) {
      setView("loading")
      return
    }

    setView("checking")
    setIsCheckingAuditStatus(true)

    const checkAuditStatus = async () => {
      try {
        let audit: Awaited<ReturnType<typeof AuditApiService.getAuditBySessionId>> | null = null
        let isCompleted = false

        if (initialAuditId) {
          try {
            audit = await AuditApiService.getAuditById(parseInt(initialAuditId))
            if (audit) {
              isCompleted = isAuditRunFinished(audit.overall_status, audit)
            }
          } catch {
            console.log("Could not fetch audit by ID, trying session ID...")
          }
        }

        if (!audit) {
          audit = await AuditApiService.getAuditBySessionId(initialAuditSessionId)
          if (audit) {
            isCompleted = isAuditRunFinished(audit.overall_status, audit)
          }
        }

        if (isCompleted) {
          if (audit.id) {
            setCurrentAuditId(audit.id)
          }
          setCurrentAuditSessionId(initialAuditSessionId)
          switchToResultsOnce(audit?.id ?? null)
          setView("results")
        } else {
          if (audit?.id) {
            setCurrentAuditId(audit.id)
          }
          setCurrentAuditSessionId(initialAuditSessionId)
            const td = audit?.technical_details
            const depthFromAudit =
              td && typeof td === "object"
                ? String(
                    td.audit_depth_requested ??
                      td.audit_depth ??
                      ""
                  ).trim()
                : ""
            if (depthFromAudit) {
              setAuditDepth(depthFromAudit)
            } else if (initialDepth) {
              setAuditDepth(initialDepth)
            }
          setView("loading")
        }
      } catch (error) {
        console.error("Error checking audit status:", error)
        setCurrentAuditSessionId(initialAuditSessionId)
        if (initialAuditId) {
          setCurrentAuditId(parseInt(initialAuditId))
        }
        setView("loading")
      } finally {
        setIsCheckingAuditStatus(false)
      }
    }

    void checkAuditStatus()
  }, [
    isOpenedInNewTab,
    hasAuditContextInUrl,
    initialAuditSessionId,
    initialAuditId,
    initialAuditGroupId,
    skipLoading,
    view,
    previousView,
    switchToResultsOnce,
  ])

  // Auto-show results if auditId or auditSessionId is in URL (for saved audit results)
  useEffect(() => {
    if ((initialAuditId || initialAuditSessionId || initialAuditGroupId) && !isOpenedInNewTab && view === "dashboard") {
      // Back from progress/results clears view to dashboard while URL params may still
      // be stale for one render — do not treat that as a deep-link into results.
      if (
        previousView === "loading" ||
        previousView === "results" ||
        previousView === "checking"
      ) {
        return
      }

      // If we have auditId or auditSessionId in URL and we're not in a new tab, show results
      if (initialAuditId) {
        setCurrentAuditId(parseInt(initialAuditId))
      }
      if (initialAuditSessionId) {
        setCurrentAuditSessionId(initialAuditSessionId)
      }
      if (initialAuditGroupId) {
        setAuditGroupId(initialAuditGroupId)
      }
      // Switch to results view after a brief delay to ensure state is set
      setTimeout(() => {
        switchToResultsOnce(initialAuditId ? parseInt(initialAuditId) : null)
      }, 100)
    }
  }, [
    initialAuditId,
    initialAuditSessionId,
    initialAuditGroupId,
    isOpenedInNewTab,
    view,
    previousView,
    switchToResultsOnce,
  ])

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

  const multiPlatformPlatforms = useMemo(
    () => Object.keys(currentAuditSessions) as AuditType[],
    [currentAuditSessions]
  )

  const isMultiPlatformView = multiPlatformPlatforms.length > 1
  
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
          if (isAuditRunFinished(status, audit)) {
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
        setWizardInitialManualUrls([])
        setWizardInitialDepth(undefined)
        // If a URL is provided (for Dev/Test URLs), use it instead of production URL
        if (url) {
          setSelectedProject({ ...project, project_domain_url: url })
        } else {
          setSelectedProject(project)
        }
        // Resolve prior audit context (platform + optional URL list for wizard pre-fill).
        let syncedAuditTypesFromPriorSession = false
        try {
          const projectAudits = await AuditApiService.getProjectAudits(project.id, { limit: 30, offset: 0 })
          const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
          const priorAuditTypes = collectAuditTypesFromAuditHistory(audits)
          const latestWithSession = audits.find((a: any) => !!a.audit_session_id)
          const latestSessionId = latestWithSession?.audit_session_id ?? project.latest_audit_session_id
          if (latestSessionId) {
            const latestAudit = await AuditApiService.getAuditBySessionId(latestSessionId)
            const requestedUrls = Array.isArray((latestAudit as any)?.technical_details?.requested_urls)
              ? (latestAudit as any).technical_details.requested_urls.map((u: unknown) => asString(u)).filter(Boolean)
              : []
            const sessionPreferredType =
              normalizeAuditTypeValue((latestAudit as any)?.technical_details?.audit_type) ??
              normalizeAuditTypeValue((latestAudit as any)?.analytics_tool) ??
              undefined
            const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
              id: project.id,
              project_analytics_tool:
                (latestAudit as any)?.analytics_tool || project?.project_analytics_tool,
              project_detected_tools: project?.project_detected_tools,
              preferredAuditType: options?.preferredAuditType ?? sessionPreferredType,
              priorAuditTypes,
            })
            setReAuditType(alignedReAuditType)
            setReAuditAllowedTypes(resolvedAllowedTypes)
            if (requestedUrls.length > 0) {
              setWizardInitialManualUrls(requestedUrls.slice(0, 100))
              setWizardInitialDepth("manual_entry")
            }
            setShowDepthDialog(true)
            return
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

        // Same Configure diagnosis wizard as the diagnostic flow (tools → depth → interactions).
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
    setWizardInitialManualUrls([])
    setWizardInitialDepth(undefined)
    const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
      id: project.id,
      project_analytics_tool: project?.project_analytics_tool,
      project_detected_tools: project?.project_detected_tools,
    })
    setReAuditType(alignedReAuditType)
    setReAuditAllowedTypes(resolvedAllowedTypes)
    setShowDepthDialog(true)
  }

  const handleDepthDialogClose = () => {
    setShowDepthDialog(false)
    setWizardInitialManualUrls([])
    setWizardInitialDepth(undefined)
  }

  const applyAuditRunStart = useCallback(
    (
      start: AuditRunStartResult,
      input: {
        projectId: number
        auditDepth: string
        auditTypes: AuditType[]
        interactionScope?: string[]
        showInfrastructureIssues?: boolean
        manualUrlCount?: number
      }
    ) => {
      const primaryPlatform = start.platforms[0] ?? input.auditTypes[0] ?? "adobe_launch"

      setAuditGroupId(start.auditGroupId ?? null)
      setCurrentAuditSessions(start.sessions)
      setActivePlatform(primaryPlatform)
      setChosenAuditType(primaryPlatform)
      setCurrentAuditSessionId(start.primarySessionId)
      setCurrentAuditId(start.primaryAuditId ?? null)

      for (const platform of start.platforms) {
        const session = start.sessions[platform]
        if (session?.sessionId) {
          saveAuditTypeForSession(session.sessionId, platform)
        }
      }

      saveActiveAuditSession({
        auditSessionId: start.primarySessionId,
        auditId: start.primaryAuditId ?? null,
        projectId: input.projectId,
        auditDepth: input.auditDepth,
        auditType: primaryPlatform,
        auditGroupId: start.auditGroupId,
        sessions: sessionsToStoredPayload(start.sessions),
        activePlatform: primaryPlatform,
        interactionScope: input.interactionScope,
        showInfrastructureIssues: input.showInfrastructureIssues,
      })

      loadProjects().catch(() => {})
      hasSwitchedToResultsRef.current = false
      setView("loading")

      let auditPageUrl = buildMultiPlatformAuditPageUrl({
        projectId: input.projectId,
        auditDepth: input.auditDepth,
        auditTypes: input.auditTypes,
        start,
        interactionScope: input.interactionScope,
      })
      if (input.manualUrlCount != null) {
        auditPageUrl += `&manualUrlCount=${encodeURIComponent(asString(input.manualUrlCount))}`
      }
      navigate(auditPageUrl)
    },
    [loadProjects, navigate, saveAuditTypeForSession]
  )

  const doRunAudit = async (
    depth: string,
    auditTypes: AuditType[],
    interactionScope?: string[],
    showInfrastructureIssues = false,
    discoveryMode = resolveDiscoveryModeForApi(),
    scanType?: string,
    tierScope?: {
      mode?: string
      tierKeys?: string[]
      byTier?: Record<string, string[]>
    }
  ) => {
    if (!selectedProject || auditTypes.length === 0) return

    try {
      const cleanDepth = asString(depth)
      const auditUrl =
        selectedProject.project_domain_url ?? selectedProject.project_url ?? "https://example.com"

      const start = await startAnalyticsPresenceAudit({
        projectId: selectedProject.id,
        url: auditUrl,
        auditDepth: cleanDepth === "manual_entry" ? "single" : cleanDepth,
        auditTypes,
        interactionScope,
        interactionScopeMode: tierScope?.mode,
        interactionScopeTierKeys: tierScope?.tierKeys,
        interactionScopeByTier: tierScope?.byTier,
        showInfrastructureIssues,
        discoveryMode: resolveDiscoveryModeForApi(discoveryMode),
        scanType,
      })

      applyAuditRunStart(start, {
        projectId: selectedProject.id,
        auditDepth: cleanDepth === "manual_entry" ? "single" : cleanDepth,
        auditTypes,
        interactionScope,
        showInfrastructureIssues,
      })
    } catch (err) {
      console.error("Error running audit:", err)
      alert("Failed to start audit. Please try again.")
    }
  }

  const doRunUrlListAudit = async (
    urls: string[],
    auditTypes: AuditType[],
    auditDepth: "single" | "10" | "25" | "50" | "100" | "all" | "entire" = "single",
    interactionScope?: string[],
    showInfrastructureIssues = false,
    discoveryMode = resolveDiscoveryModeForApi(),
    scanType?: string,
    tierScope?: {
      mode?: string
      tierKeys?: string[]
      byTier?: Record<string, string[]>
    }
  ) => {
    if (!selectedProject || urls.length === 0 || auditTypes.length === 0) return
    try {
      const cleanAuditDepth = auditDepth === "entire" ? "all" : auditDepth
      const auditUrl =
        selectedProject.project_domain_url ?? selectedProject.project_url ?? "https://example.com"
      const start = await startAnalyticsPresenceAudit({
        projectId: selectedProject.id,
        url: auditUrl,
        urls,
        auditDepth: cleanAuditDepth,
        auditTypes,
        interactionScope,
        interactionScopeMode: tierScope?.mode,
        interactionScopeTierKeys: tierScope?.tierKeys,
        interactionScopeByTier: tierScope?.byTier,
        showInfrastructureIssues,
        discoveryMode: resolveDiscoveryModeForApi(discoveryMode),
        scanType,
      })

      applyAuditRunStart(start, {
        projectId: selectedProject.id,
        auditDepth: cleanAuditDepth,
        auditTypes,
        interactionScope,
        showInfrastructureIssues,
        manualUrlCount: urls.length,
      })
    } catch (err) {
      console.error("Error running URL-list re-audit:", err)
      alert("Failed to start URL-list re-audit. Please try again.")
    }
  }

  const handleDepthConfirm = async (payload: AuditDepthConfirmPayload) => {
    if (!selectedProject) return
    setAuditDepth(payload.depth)
    setShowDepthDialog(false)
    setWizardInitialManualUrls([])
    setWizardInitialDepth(undefined)
    setDiagnosisInteractionScope(payload.interactionScope)

    const auditTypes =
      payload.auditTypes && payload.auditTypes.length > 0
        ? payload.auditTypes
        : [payload.auditType as AuditType]
    const auditType = auditTypes[0]
    setReAuditType(auditType)

    const analyticsTool = resolveProjectAnalyticsToolFromSelection({
      selectedToolIds: payload.selectedToolIds,
      auditType: payload.auditType,
    })
    if (analyticsTool && selectedProject.id) {
      try {
        await persistProjectSelectedTool(selectedProject.id, analyticsTool)
        setSelectedProject({ ...selectedProject, project_analytics_tool: analyticsTool })
        loadProjects().catch(() => {})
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
        auditTypes,
        "single",
        payload.interactionScope,
        payload.showInfrastructureIssues,
        resolveDiscoveryModeForApi(payload.discoveryMode),
        payload.scanType,
        {
          mode: payload.interactionScopeMode,
          tierKeys: payload.interactionScopeTierKeys,
          byTier: payload.interactionScopeByTier,
        }
      )
      return
    }

    const cleanDepth =
      payload.depth === "manual_entry" ? "single" : asString(payload.depth)

    await doRunAudit(
      cleanDepth,
      auditTypes,
      payload.interactionScope,
      payload.showInfrastructureIssues,
      resolveDiscoveryModeForApi(payload.discoveryMode),
      payload.scanType,
      {
        mode: payload.interactionScopeMode,
        tierKeys: payload.interactionScopeTierKeys,
        byTier: payload.interactionScopeByTier,
      }
    )
  }

  const handleBackToDashboard = useCallback(() => {
    // Always return to the audit module dashboard (/audit), not the app home dashboard (/).
    // Clear the URL first so stale audit query params cannot re-hydrate results/progress.
    navigate("/audit", { replace: true })
    hasSwitchedToResultsRef.current = false
    hasCheckedInitialAuditStatusRef.current = false
    hasRestoredFromStorageRef.current = false
    lastOpenedResultsDeepLinkRef.current = ""
    setIsLiveResults(false)
    setView("dashboard")
    setCurrentAuditId(null)
    setCurrentAuditSessionId(null)
    setAuditGroupId(null)
    setCurrentAuditSessions({})
    setActivePlatform("adobe_launch")
    clearActiveAuditSession()
    loadProjects().catch(() => {})
  }, [loadProjects, navigate])

  const handleCompletionNavigation = useCallback(
    (finalAuditId?: number | null) => {
      // Audit finished: this is no longer a "live" partial view.
      const firstTransition = !hasSwitchedToResultsRef.current
      setIsLiveResults(false)
      const stored = readActiveAuditSession()
      if (shouldRetainActiveAuditSession(stored)) {
        saveActiveAuditSession({
          ...stored!,
          auditId: finalAuditId ?? stored?.auditId ?? null,
          sessions: sessionsToStoredPayload(currentAuditSessions),
        })
      }
      switchToResultsOnce(finalAuditId ?? null)
      if (firstTransition) {
        playCompletionSound()
      }
      loadProjects().catch(() => {})
    },
    [switchToResultsOnce, loadProjects, currentAuditSessions]
  )

  // "Live Result" from the progress page: open the Results page while the audit keeps
  // running. Keep the active session so the user can go back to progress, and don't trip
  // the one-shot completion guard. Resolve audit id when possible so results load by id.
  const handleViewLiveResults = useCallback(() => {
    setIsLiveResults(true)
    setView("results")
    if (!currentAuditId && currentAuditSessionId) {
      void AuditApiService.getAuditBySessionId(currentAuditSessionId)
        .then((audit) => {
          if (audit?.id) setCurrentAuditId(audit.id)
        })
        .catch(() => {
          // Session-based fetch in AuditResults still works without an id.
        })
    }
  }, [currentAuditId, currentAuditSessionId])

  // Back from a live Results view returns to the progress page (audit still running).
  const handleBackToProgress = useCallback(() => {
    setIsLiveResults(false)
    setView("loading")
  }, [])

  const handleGroupCancelled = useCallback(() => {
    clearActiveAuditSession()
    setView("dashboard")
    setSelectedProject(null)
    setCurrentAuditId(null)
    setCurrentAuditSessionId(null)
    setAuditGroupId(null)
    setCurrentAuditSessions({})
    setActivePlatform("adobe_launch")
    navigate("/audit", { replace: true })
    loadProjects().catch(() => {})
  }, [loadProjects, navigate])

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
  
  useAuditStatusPolling(
    view,
    isMultiPlatformView ? null : currentAuditSessionId,
    handleAuditCompleted
  )
  useAuditGroupStatusPolling(
    view,
    isMultiPlatformView ? currentAuditSessions : {},
    handleAuditCompleted
  )
  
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
        setAuditGroupId(null)
        setCurrentAuditSessions({})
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
        setAuditGroupId(null)
        setCurrentAuditSessions({})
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

  const inspectTargetUrl = useMemo(() => {
    const fromSelected =
      selectedProject?.project_domain_url ?? selectedProject?.project_url
    if (fromSelected) return String(fromSelected)
    if (resolvedProjectId == null) return ""
    const match = projects.find((p) => Number(p.id) === Number(resolvedProjectId))
    return String(match?.project_domain_url ?? match?.project_url ?? "")
  }, [selectedProject, resolvedProjectId, projects])

  return (
    <div className={`min-w-0 max-w-full flex-1 ${view === "loading" ? "bg-[#F7F8FA]" : "bg-white"}`}>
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
        <div className="flex min-h-full items-center justify-center p-8">
          <div className="text-center">
            <h2 className="text-xl font-semibold text-gray-900">Loading audit...</h2>
            <p className="mt-2 text-sm text-gray-600">Checking latest audit status</p>
          </div>
        </div>
      )}
      {view === "loading" && (
        <AuditLoading
          depth={auditDepth}
          auditSessionId={currentAuditSessionId ?? undefined}
          auditId={currentAuditId ?? undefined}
          auditType={chosenAuditType ?? activePlatform ?? undefined}
          targetUrl={inspectTargetUrl}
          interactionScope={diagnosisInteractionScope}
          onViewLiveResults={currentAuditSessionId ? handleViewLiveResults : undefined}
          onBack={handleBackToDashboard}
        />
      )}
      {view === "results" && isMultiPlatformView ? (
        <MultiPlatformAuditResults
          sessions={currentAuditSessions}
          platforms={multiPlatformPlatforms}
          activePlatform={activePlatform}
          onActivePlatformChange={setActivePlatform}
          projectId={resolvedProjectId}
          isLive={isLiveResults}
          onBack={isLiveResults ? handleBackToProgress : handleBackToDashboard}
          onRunFinished={handleCompletionNavigation}
          onGroupCancelled={handleGroupCancelled}
        />
      ) : null}
      {view === "results" && !isMultiPlatformView ? (
        <AuditResults
          onBack={isLiveResults ? handleBackToProgress : handleBackToDashboard}
          auditId={currentAuditId ?? undefined}
          auditSessionId={currentAuditSessionId ?? undefined}
          projectId={resolvedProjectId}
          preferredAuditType={chosenAuditType || activePlatform || undefined}
          isLive={isLiveResults}
          onRunFinished={handleCompletionNavigation}
        />
      ) : null}

      <AuditDepthDialog
        open={showDepthDialog}
        onClose={handleDepthDialogClose}
        onConfirm={handleDepthConfirm}
        projectName={selectedProject?.title || selectedProject?.project_name}
        projectId={selectedProject?.id}
        defaultAuditType={reAuditType}
        allowedAuditTypes={reAuditAllowedTypes}
        detectedToolsRaw={selectedProject?.project_detected_tools}
        projectAnalyticsTool={selectedProject?.project_analytics_tool}
        preselectDetectedTools
        initialInteractionScope={diagnosisInteractionScope}
        startStep={1}
        skipReviewStep
        baseUrl={selectedProject?.project_domain_url ?? selectedProject?.project_url ?? ""}
        allowAnyDomain={canAuditAnySiteUser}
        maxManualUrls={100}
        initialManualUrls={wizardInitialManualUrls}
        initialDepth={wizardInitialDepth}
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
    if (isAuditLivePartial(audit)) return false
    
    if (audit.overall_status && completedStatuses.includes(audit.overall_status)) {
      console.log('Audit completed - detected via audit record:', audit.overall_status)
      return true
    }
    
    if (audit.status && completedStatuses.includes(audit.status)) {
      console.log('Audit completed - detected via status field:', audit.status)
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
    const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL", "UNKNOWN"]
    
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

function useAuditGroupStatusPolling(
  view: string,
  sessions: AuditSessionMap,
  onCompleted: () => void
): void {
  const sessionIds = useMemo(
    () =>
      Object.values(sessions)
        .map((session) => session?.sessionId)
        .filter((id): id is string => Boolean(id)),
    [sessions]
  )

  useEffect(() => {
    if (view !== "loading" || sessionIds.length === 0) return

    let active = true
    let timer: ReturnType<typeof setTimeout> | null = null
    let backoffMs = 800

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
      "UNKNOWN",
    ]

    const poll = async () => {
      try {
        const statuses = await Promise.all(
          sessionIds.map(async (sessionId) => {
            try {
              const audit = await AuditApiService.getAuditBySessionId(sessionId)
              return firstString(audit?.overall_status, audit?.status).toUpperCase()
            } catch {
              const status = await AuditApiService.getAuditStatus(sessionId)
              return asString(status?.status).toUpperCase()
            }
          })
        )

        if (!active) return

        const allComplete =
          statuses.length === sessionIds.length &&
          statuses.every((status) => completedStatuses.includes(status))

        if (allComplete) {
          onCompleted()
          return
        }
      } catch (error) {
        console.error("Error polling multi-platform audit status:", error)
        backoffMs = Math.min(backoffMs * 1.5, 15000)
      }

      timer = setTimeout(poll, backoffMs)
      backoffMs = Math.min(backoffMs * 1.2, 2500)
    }

    timer = setTimeout(poll, 300)

    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [view, sessionIds, onCompleted])
}

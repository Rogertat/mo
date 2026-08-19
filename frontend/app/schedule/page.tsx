"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ChevronDown,
  Eye,
  Filter,
  Loader2,
  Play,
  Plus,
  RotateCcw,
  ScanSearch,
  Search,
  StopCircle,
  Trash2,
  ArrowUpDown,
  ArrowUp,
  ArrowDown,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { useToast } from "@/components/ui/use-toast"
import { ScanTypePicker } from "@/components/ui/scan-type-picker"
import { AuditWizardInteractionPicker } from "@/components/ui/audit-wizard-interaction-picker"
import { ManualUrlEntryPanel, normalizeManualUrlList } from "@/components/manual-url-entry-panel"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { SmartScanStep } from "@/components/smart-scan-step"
import { AuditApiService, type AuditSchedule, type QuickScanResponse } from "@/lib/audit-api"
import { ProjectsApi, type Project } from "@/lib/api/projects-api"
import {
  AUDIT_PLATFORM_LABELS,
  backendTypeToFrontend,
  buildAuditResultsPageUrl,
  toBackendAuditType,
} from "@/lib/audit-multi-platform"
import { normalizeAuditTypeValue } from "@/lib/audit-reaudit-dialog-types"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import { getActiveFilterKeysSync } from "@/lib/audit-interaction-filter-taxonomy"
import { ensureScanUrl, validateScanUrlInput } from "@/lib/audit-url-normalize"
import {
  createOrReuseScheduleProject,
  findProjectsForUrl,
  persistScheduleDiagnoseResults,
  projectHasKnownTools,
  resolveScheduleToolOptions,
} from "@/lib/schedule-diagnose"
import { QUICK_SCAN_COPY } from "@/lib/quick-scan-copy"
import {
  SCAN_TYPE_DEEP,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_TAG,
  auditDepthForScanType,
  scanTypeAutoSelectsInteractions,
  scanTypeLabel,
  type PageScanMode,
  type ScanType,
} from "@/lib/scan-types"
import {
  SCHEDULE_PAGE_SCAN_MAX_URLS,
  isScheduleRunning,
  schedulePlatformBadgeClass,
  scheduleStatusBadgeClass,
  scheduleStatusDetailText,
  scheduleStatusLabel,
} from "@/lib/schedule-ui"
import { canRunAudit, getStoredUserRole } from "@/lib/user-roles"
import { parseBackendUtcDate } from "@/lib/regional-time"
import { scheduleAuditTypeSelectOptions } from "@/lib/audit-reaudit-dialog-types"
import {
  flattenTierInteractionScope,
  loadAuditInteractionCatalog,
  type AuditInteractionScopeMode,
} from "@/lib/interaction-management"
import { AuditMultiTierControls } from "@/components/ui/audit-multi-tier-controls"
import { cn } from "@/lib/utils"
import { ProjectPagination } from "@/components/project-pagination"
import { useRegionalTime } from "@/context/regional-time-context"
import {
  dateTimeLocalToUtcIso,
  isPastRegionalDateTimeInput,
} from "@/lib/regional-time"

type DiagnoseStatus = "idle" | "preparing" | "scanning" | "ready" | "failed" | "no_tools"

/** Post-diagnose create wizard — one step visible at a time (left/right nav). */
type CreateWizardStep = "tool" | "scan" | "interactions" | "timing"

const PAGE_SCAN_MAX_URLS = SCHEDULE_PAGE_SCAN_MAX_URLS

function withUrlScheme(value: string): string {
  const trimmed = String(value ?? "").trim()
  if (!trimmed) return ""
  return trimmed.startsWith("http://") || trimmed.startsWith("https://")
    ? trimmed
    : `https://${trimmed}`
}

function resolveAllInteractionKeys(): string[] {
  return getActiveFilterKeysSync().map((item) => item.key)
}

async function loadCatalogInteractionKeys(
  mode: AuditInteractionScopeMode,
  selectedTier: string[]
) {
  return loadAuditInteractionCatalog(mode, selectedTier)
}

function emptyTierScopeMap(tierKeys: string[]): Record<string, string[]> {
  const out: Record<string, string[]> = {}
  for (const key of tierKeys) out[key] = []
  return out
}

function showsInteractionPicker(scanType: ScanType): boolean {
  // Deep Scan always includes all interactions — no picker in Schedule.
  return scanType === SCAN_TYPE_PAGE
}

function getCreateWizardSteps(scanType: ScanType): CreateWizardStep[] {
  if (showsInteractionPicker(scanType)) {
    return ["tool", "scan", "interactions", "timing"]
  }
  return ["tool", "scan", "timing"]
}

type ScheduleSortColumn = "website" | "scan" | "timing" | "status"
type ScheduleSortDirection = "asc" | "desc"

const SCHEDULE_PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const

function scheduleStatusFilterKey(schedule: AuditSchedule): string {
  const label = scheduleStatusLabel(schedule).toLowerCase()
  if (label === "running") return "running"
  if (label === "completed") return "completed"
  if (label === "failed") return "failed"
  if (label === "cancelled") return "cancelled"
  return "scheduled"
}

function schedulePlatformLabel(schedule: AuditSchedule): string {
  const platform =
    normalizeAuditTypeValue(schedule.audit_type) ?? backendTypeToFrontend(schedule.audit_type)
  return AUDIT_PLATFORM_LABELS[platform] ?? schedule.audit_type
}

function scheduleSortValue(schedule: AuditSchedule, column: ScheduleSortColumn): string | number {
  if (column === "website") {
    return String(schedule.project_name ?? `Project ${schedule.project_id}`).toLowerCase()
  }
  if (column === "scan") {
    return `${scanTypeLabel(schedule.scan_type ?? "page_scan")} ${schedulePlatformLabel(schedule)}`.toLowerCase()
  }
  if (column === "timing") {
    const when = schedule.next_run_at ?? schedule.run_at ?? ""
    const date = parseBackendUtcDate(when)
    return date ? date.getTime() : 0
  }
  return scheduleStatusLabel(schedule).toLowerCase()
}

export default function SchedulePage() {
  const navigate = useNavigate()
  const { toast } = useToast()
  const { formatDateTime, nowDateTimeInput, ianaTimeZone } = useRegionalTime()
  const canRunAuditUser = canRunAudit(getStoredUserRole())

  const [schedules, setSchedules] = useState<AuditSchedule[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [stoppingScheduleId, setStoppingScheduleId] = useState<number | null>(null)
  const [deletingScheduleId, setDeletingScheduleId] = useState<number | null>(null)
  const [bulkDeletingSchedules, setBulkDeletingSchedules] = useState(false)
  const [runningNowScheduleId, setRunningNowScheduleId] = useState<number | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [searchTerm, setSearchTerm] = useState("")
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [scanTypeFilter, setScanTypeFilter] = useState("all")
  const [statusFilter, setStatusFilter] = useState("all-status")
  const [scheduleTypeFilter, setScheduleTypeFilter] = useState("all")
  const [sortColumn, setSortColumn] = useState<ScheduleSortColumn | null>("timing")
  const [sortDirection, setSortDirection] = useState<ScheduleSortDirection>("desc")
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  const [targetUrl, setTargetUrl] = useState("")
  const [scanType, setScanType] = useState<ScanType>(SCAN_TYPE_PAGE)
  const [pageScanMode, setPageScanMode] = useState<PageScanMode>("single")
  const [manualUrls, setManualUrls] = useState<string[]>([""])
  const [manualUrlError, setManualUrlError] = useState("")
  const manualEntryUploadRef = useRef<HTMLDivElement>(null)
  const [auditType, setAuditType] = useState("aep_websdk")
  const [toolOptions, setToolOptions] = useState<{ value: string; label: string }[]>([])
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [scopeMode, setScopeMode] = useState<AuditInteractionScopeMode>("default")
  const [selectedTierKeys, setSelectedTierKeys] = useState<string[]>(["tier_1"])
  const [activeTierKey, setActiveTierKey] = useState("tier_1")
  const [tierCatalogByKey, setTierCatalogByKey] = useState<Record<string, string[]>>({})
  const [tierScopeByKey, setTierScopeByKey] = useState<Record<string, string[]>>({})
  const [tierOptions, setTierOptions] = useState<{ key: string; name: string }[]>([
    { key: "tier_1", name: "Tier 1" },
    { key: "tier_2", name: "Tier 2" },
    { key: "tier_3", name: "Tier 3" },
    { key: "not_applicable", name: "Non Relevant" },
  ])
  const [catalogKeys, setCatalogKeys] = useState<string[] | null>(null)
  const [scopeLoading, setScopeLoading] = useState(false)
  const [scheduleType, setScheduleType] = useState<"once" | "interval_days">("once")
  const [runAt, setRunAt] = useState("")
  const [intervalDays, setIntervalDays] = useState(7)

  const [diagnoseStatus, setDiagnoseStatus] = useState<DiagnoseStatus>("idle")
  const [diagnosedProject, setDiagnosedProject] = useState<Project | null>(null)
  const [scanKey, setScanKey] = useState(0)
  const [createStep, setCreateStep] = useState<CreateWizardStep>("tool")

  const canConfigureSchedule = diagnoseStatus === "ready" && !!diagnosedProject

  const wizardSteps = useMemo(() => getCreateWizardSteps(scanType), [scanType])
  const wizardStepIndex = Math.max(0, wizardSteps.indexOf(createStep))
  const isFirstWizardStep = wizardStepIndex <= 0
  const isLastWizardStep = wizardStepIndex >= wizardSteps.length - 1

  useEffect(() => {
    if (!canConfigureSchedule) return
    if (!wizardSteps.includes(createStep)) {
      setCreateStep(wizardSteps[0] ?? "tool")
    }
  }, [canConfigureSchedule, createStep, wizardSteps])

  const applyProjectTools = useCallback((project: Project) => {
    const resolved = resolveScheduleToolOptions(project)
    setToolOptions(resolved.options)
    if (resolved.options.length > 0) {
      const preferredValue = resolved.alignedType
        ? scheduleAuditTypeSelectOptions([resolved.alignedType])[0]?.value
        : undefined
      const preferred =
        resolved.options.find((o) => o.value === preferredValue) || resolved.options[0]
      setAuditType(preferred.value)
      setDiagnoseStatus("ready")
      setCreateStep("tool")
    } else {
      setDiagnoseStatus("no_tools")
    }
  }, [])

  const resetDiagnoseState = useCallback(() => {
    setDiagnoseStatus("idle")
    setDiagnosedProject(null)
    setToolOptions([])
  }, [])

  const handleInteractionScopeChange = useCallback((scope: string[]) => {
    setInteractionScope(scope)
  }, [])

  const refreshCatalogScope = useCallback(
    async (
      mode: AuditInteractionScopeMode,
      selectedTier: string[],
      { autoSelect }: { autoSelect: boolean }
    ) => {
      setScopeLoading(true)
      try {
        const tiersToLoad =
          mode === "tier" ? (selectedTier.length ? selectedTier : ["tier_1"]) : []
        const { keys, tiers, byTier } = await loadCatalogInteractionKeys(
          mode,
          tiersToLoad.length ? tiersToLoad : ["tier_1"]
        )
        if (tiers.length) setTierOptions(tiers)
        setCatalogKeys(keys)
        if (mode === "tier") {
          setTierCatalogByKey(byTier)
          setTierScopeByKey((prev) => {
            const next: Record<string, string[]> = {
              ...emptyTierScopeMap(tiersToLoad),
            }
            for (const tier of tiersToLoad) {
              const catalog = byTier[tier] || []
              if (autoSelect) {
                next[tier] = [...catalog]
              } else {
                next[tier] = (prev[tier] || []).filter((key) => catalog.includes(key))
              }
            }
            setInteractionScope(flattenTierInteractionScope(tiersToLoad, next))
            return next
          })
        } else {
          setTierCatalogByKey({})
          setTierScopeByKey({})
          if (autoSelect) {
            setInteractionScope(keys)
          } else {
            setInteractionScope((prev) => prev.filter((key) => keys.includes(key)))
          }
        }
      } catch (error) {
        console.warn("Failed to load interaction catalog scope", error)
        await ensureAuditInteractionFiltersLoaded()
        const fallback = resolveAllInteractionKeys()
        setCatalogKeys(mode === "default" ? fallback : [])
        if (autoSelect && mode === "default") {
          setInteractionScope(fallback)
        }
      } finally {
        setScopeLoading(false)
      }
    },
    []
  )

  const updateActiveTierInteractionScope = useCallback(
    (keys: string[]) => {
      setTierScopeByKey((prev) => {
        const next = { ...prev, [activeTierKey]: keys }
        setInteractionScope(flattenTierInteractionScope(selectedTierKeys, next))
        return next
      })
    },
    [activeTierKey, selectedTierKeys]
  )

  const handleSelectedTiersChange = useCallback(
    (nextTiers: string[]) => {
      setSelectedTierKeys(nextTiers)
      setActiveTierKey((prev) =>
        nextTiers.includes(prev) ? prev : nextTiers[0] || "tier_1"
      )
      void refreshCatalogScope("tier", nextTiers, {
        autoSelect: scanType === SCAN_TYPE_DEEP,
      })
    },
    [refreshCatalogScope, scanType]
  )

  const applyScanTypeChange = (next: ScanType) => {
    setScanType(next)
    if (next !== SCAN_TYPE_PAGE) {
      setPageScanMode("single")
      setManualUrls([""])
      setManualUrlError("")
    }
    if (next === SCAN_TYPE_TAG) {
      setInteractionScope([])
      return
    }
    if (scanTypeAutoSelectsInteractions(next)) {
      void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: true })
      return
    }
    setInteractionScope([])
    void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: false })
  }

  const validateWizardStep = (step: CreateWizardStep): string | null => {
    if (step === "tool") {
      if (!auditType) return "Select a platform before continuing."
      return null
    }
    if (step === "scan") {
      if (scanType === SCAN_TYPE_PAGE && pageScanMode === "manual_entry") {
        const result = normalizeManualUrlList(manualUrls, {
          maxUrls: PAGE_SCAN_MAX_URLS,
          baseUrl: withUrlScheme(targetUrl),
          allowAnyDomain: false,
        })
        if ("error" in result) {
          setManualUrlError(result.error)
          return result.error
        }
        setManualUrlError("")
      }
      if (
        scanType === SCAN_TYPE_DEEP &&
        scopeMode === "tier" &&
        interactionScope.length === 0
      ) {
        return "Select at least one tier interaction to continue."
      }
      return null
    }
    if (step === "interactions") {
      if (showsInteractionPicker(scanType) && interactionScope.length === 0) {
        return "Select at least one interaction to continue."
      }
      return null
    }
    return null
  }

  const goWizardBack = () => {
    const idx = wizardSteps.indexOf(createStep)
    if (idx <= 0) return
    setCreateStep(wizardSteps[idx - 1]!)
  }

  const goWizardNext = async () => {
    const error = validateWizardStep(createStep)
    if (error) {
      toast({ title: "Almost there", description: error, variant: "destructive" })
      return
    }
    if (createStep === "scan" && scanTypeAutoSelectsInteractions(scanType)) {
      if (scopeMode === "default" || interactionScope.length === 0) {
        await refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: true })
      }
    }
    const idx = wizardSteps.indexOf(createStep)
    if (idx < 0 || idx >= wizardSteps.length - 1) return
    setCreateStep(wizardSteps[idx + 1]!)
  }

  useEffect(() => {
    if (!canConfigureSchedule) return
    if (createStep === "interactions" && scanType === SCAN_TYPE_PAGE) {
      void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: false })
    }
    if (createStep === "scan" && scanType === SCAN_TYPE_DEEP) {
      void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: true })
    }
  }, [canConfigureSchedule, createStep, scanType, scopeMode, selectedTierKeys, refreshCatalogScope])

  const loadData = async () => {
    setIsLoading(true)
    try {
      const [scheduleResp, projectList] = await Promise.all([
        AuditApiService.getAllAuditSchedules(true, 1, 100, "all"),
        ProjectsApi.getProjects(),
      ])
      setSchedules(scheduleResp.schedules ?? [])
      setProjects(Array.isArray(projectList) ? projectList : [])
    } catch (error) {
      console.error("Failed to load schedules:", error)
      toast({
        title: "Failed to load schedules",
        description: "Unable to load scheduled audits.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void loadData()
  }, [])

  useEffect(() => {
    const hasRunning = schedules.some((s) => isScheduleRunning(s))
    if (!hasRunning) return
    const timer = window.setInterval(() => {
      void loadData()
    }, 15000)
    return () => window.clearInterval(timer)
  }, [schedules])

  const resetCreateForm = () => {
    setTargetUrl("")
    setRunAt("")
    setScheduleType("once")
    setScanType(SCAN_TYPE_PAGE)
    setPageScanMode("single")
    setManualUrls([""])
    setManualUrlError("")
    setInteractionScope([])
    setScopeMode("default")
    setSelectedTierKeys(["tier_1"])
    setActiveTierKey("tier_1")
    setTierCatalogByKey({})
    setTierScopeByKey({})
    setCatalogKeys(null)
    setScopeLoading(false)
    setIntervalDays(7)
    setCreateStep("tool")
    resetDiagnoseState()
  }

  const handleUrlChange = (value: string) => {
    setTargetUrl(value)
    if (diagnoseStatus !== "idle") {
      resetDiagnoseState()
    }
  }

  const handleDiagnose = async (forceRescan = false) => {
    const validation = validateScanUrlInput(targetUrl)
    if (!validation.ok) {
      toast({
        title: targetUrl.trim() ? "Invalid URL" : "URL required",
        description: validation.error,
        variant: "destructive",
      })
      return
    }
    const url = validation.url

    try {
      setDiagnoseStatus("preparing")
      const { project, isNew } = await createOrReuseScheduleProject({
        url,
        existingProjects: projects,
      })

      // Refresh local list so Audit dashboard will see the site.
      setProjects((prev) => {
        if (prev.some((p) => Number(p.id) === Number(project.id))) {
          return prev.map((p) => (Number(p.id) === Number(project.id) ? { ...p, ...project } : p))
        }
        return [project, ...prev]
      })
      setDiagnosedProject(project)

      // New projects and projects without real platform evidence must run smart scan.
      // Do not invent "Launch" from an empty analytics tool (that skipped first Diagnose).
      if (!forceRescan && !isNew && projectHasKnownTools(project)) {
        applyProjectTools(project)
        toast({
          title: "Platforms ready",
          description: "Using platforms already diagnosed for this site.",
        })
        return
      }

      setDiagnoseStatus("scanning")
      setScanKey((k) => k + 1)
    } catch (error: any) {
      console.error("Schedule diagnose failed:", error)
      setDiagnoseStatus("failed")
      toast({
        title: "Diagnose failed",
        description: error?.message ?? "Unable to diagnose this URL. Please try again.",
        variant: "destructive",
      })
    }
  }

  const handleSmartScanComplete = useCallback(
    async (results: QuickScanResponse) => {
      if (!diagnosedProject?.id) {
        setDiagnoseStatus("failed")
        return
      }
      try {
        const persisted = await persistScheduleDiagnoseResults(diagnosedProject.id, results)
        const updatedProject: Project = {
          ...diagnosedProject,
          project_detected_tools: persisted.detectedToolsString,
          project_analytics_tool:
            persisted.analyticsTool ?? diagnosedProject.project_analytics_tool ?? "",
        }
        setDiagnosedProject(updatedProject)
        setProjects((prev) =>
          prev.map((p) => (Number(p.id) === Number(updatedProject.id) ? { ...p, ...updatedProject } : p))
        )

        if (persisted.detectedKeys.length === 0) {
          setToolOptions([])
          setDiagnoseStatus("no_tools")
          toast({
            title: "No supported platform",
            description: QUICK_SCAN_COPY.noSupportedPlatform,
          })
          return
        }

        applyProjectTools(updatedProject)
        toast({
          title: "Diagnose complete",
          description: "Select a platform and finish scheduling. Results will appear on Audit after the run.",
        })
      } catch (error: any) {
        console.error("Failed to persist schedule diagnose results:", error)
        setDiagnoseStatus("failed")
        toast({
          title: "Diagnose failed",
          description: error?.message ?? "Could not save detected platforms.",
          variant: "destructive",
        })
      }
    },
    [applyProjectTools, diagnosedProject, toast]
  )

  const handleSmartScanCancelled = useCallback(() => {
    setDiagnoseStatus("idle")
  }, [])

  const matchedHint = useMemo(() => {
    if (!targetUrl.trim()) return "Enter a URL, then Diagnose to detect platforms."
    const matched = findProjectsForUrl(projects, targetUrl)
    if (matched.length > 0 && projectHasKnownTools(matched[0])) {
      return "This site is already on Audit — Diagnose will reuse its platforms (or re-scan if you choose)."
    }
    if (matched.length > 0) {
      return "Site exists on Audit but platforms are unknown — Diagnose will scan them."
    }
    return "New site — Diagnose will create it on Audit and detect platforms."
  }, [projects, targetUrl])

  const handleCreate = async () => {
    const url = withUrlScheme(targetUrl)
    if (!url) {
      toast({ title: "URL required", description: "Enter the site URL to schedule.", variant: "destructive" })
      return
    }
    if (!diagnosedProject || diagnoseStatus !== "ready") {
      toast({
        title: "Diagnose required",
        description: "Diagnose the URL and select a platform before creating the schedule.",
        variant: "destructive",
      })
      return
    }
    if (!auditType) {
      toast({
        title: "Tool required",
        description: "Select a platform for the scheduled audit.",
        variant: "destructive",
      })
      return
    }
    if (showsInteractionPicker(scanType) && interactionScope.length === 0) {
      toast({
        title: "Interactions required",
        description: "Select at least one interaction for Page Scan.",
        variant: "destructive",
      })
      return
    }
    if (
      scanType === SCAN_TYPE_DEEP &&
      scopeMode === "tier" &&
      interactionScope.length === 0
    ) {
      toast({
        title: "Interactions required",
        description: "Select at least one interaction across the chosen tiers.",
        variant: "destructive",
      })
      return
    }
    if (scheduleType === "once" && !runAt) {
      toast({
        title: "Date and time required",
        description: "Choose when the one-time schedule should run.",
        variant: "destructive",
      })
      return
    }
    if (runAt && isPastRegionalDateTimeInput(runAt, ianaTimeZone)) {
      toast({ title: "Invalid date/time", description: "Schedule time cannot be in the past.", variant: "destructive" })
      return
    }
    if (scheduleType === "interval_days" && (!intervalDays || intervalDays < 1)) {
      toast({ title: "Invalid interval", description: "Interval days must be at least 1.", variant: "destructive" })
      return
    }

    try {
      setIsSaving(true)
      let scopeToSend: string[] | undefined
      if (scanType === SCAN_TYPE_TAG) {
        scopeToSend = undefined
      } else if (scopeMode === "tier") {
        const flat = flattenTierInteractionScope(selectedTierKeys, tierScopeByKey)
        if (flat.length > 0) {
          scopeToSend = flat
        } else {
          const { byTier } = await loadCatalogInteractionKeys("tier", selectedTierKeys)
          scopeToSend = flattenTierInteractionScope(selectedTierKeys, byTier)
        }
      } else if (scanTypeAutoSelectsInteractions(scanType)) {
        try {
          const { keys } = await loadCatalogInteractionKeys("default", ["tier_1"])
          scopeToSend = keys.length > 0 ? keys : interactionScope
        } catch {
          await ensureAuditInteractionFiltersLoaded()
          const keys = resolveAllInteractionKeys()
          scopeToSend = keys.length > 0 ? keys : interactionScope
        }
      } else {
        scopeToSend = interactionScope
      }

      const pageMode: PageScanMode = scanType === SCAN_TYPE_PAGE ? pageScanMode : "single"
      const rawDepth = auditDepthForScanType(scanType, pageMode)
      // Backend treats explicit URL lists as depth=single (same as normal audit wizard).
      const auditDepth = rawDepth === "manual_entry" ? "single" : rawDepth

      let targetUrls: string[] = [url]
      if (scanType === SCAN_TYPE_PAGE && pageScanMode === "manual_entry") {
        const result = normalizeManualUrlList(manualUrls, {
          maxUrls: PAGE_SCAN_MAX_URLS,
          baseUrl: url,
          allowAnyDomain: false,
        })
        if ("error" in result) {
          setManualUrlError(result.error)
          toast({
            title: "Pages required",
            description: result.error,
            variant: "destructive",
          })
          setIsSaving(false)
          return
        }
        targetUrls = result.urls
        setManualUrlError("")
      }

      await AuditApiService.createAuditSchedule({
        project_id: Number(diagnosedProject.id),
        target_url: targetUrls[0] || url,
        target_urls: targetUrls,
        // Canonical backend id (gtm | launch | aep_websdk) — never UI adobe_launch.
        audit_type: toBackendAuditType(auditType),
        audit_depth: auditDepth,
        scan_type: scanType,
        interaction_scope: scopeToSend?.length ? scopeToSend : undefined,
        schedule_type: scheduleType,
          run_at: (() => {
            if (scheduleType === "once") {
              return dateTimeLocalToUtcIso(runAt, ianaTimeZone) ?? undefined
            }
            if (runAt) {
              return dateTimeLocalToUtcIso(runAt, ianaTimeZone) ?? undefined
            }
            return undefined
          })(),
        interval_days: scheduleType === "interval_days" ? intervalDays : undefined,
      })
      toast({
        title: "Schedule created",
        description: "When it runs, the audit result will also appear on the Audit dashboard.",
      })
      setShowCreate(false)
      resetCreateForm()
      await loadData()
    } catch (error) {
      console.error("Failed to create schedule:", error)
      toast({
        title: "Failed to create schedule",
        description: "Please check the form and try again.",
        variant: "destructive",
      })
    } finally {
      setIsSaving(false)
    }
  }

  const handleStop = async (schedule: AuditSchedule) => {
    if (stoppingScheduleId === schedule.id) return
    const wasRunning = isScheduleRunning(schedule)
    setStoppingScheduleId(schedule.id)
    try {
      await AuditApiService.updateAuditSchedule(schedule.id, { is_active: false })
      toast({
        title: wasRunning ? "Scan stopped" : "Schedule stopped",
        description: wasRunning
          ? "The running scan was cancelled."
          : "Future runs for this schedule are disabled.",
      })
      await loadData()
    } catch (error) {
      console.error("Failed to stop schedule:", error)
      toast({ title: "Failed to stop schedule", variant: "destructive" })
    } finally {
      setStoppingScheduleId(null)
    }
  }

  const handleDeleteSchedule = async (schedule: AuditSchedule) => {
    if (deletingScheduleId === schedule.id) return
    setDeletingScheduleId(schedule.id)
    try {
      await AuditApiService.deleteAuditSchedule(schedule.id)
      toast({
        title: "Schedule deleted",
        description: "This scheduled scan has been deactivated.",
      })
      await loadData()
    } catch (error) {
      console.error("Failed to delete schedule:", error)
      toast({ title: "Failed to delete schedule", variant: "destructive" })
    } finally {
      setDeletingScheduleId(null)
    }
  }

  const handleDeleteAllSchedules = async () => {
    if (bulkDeletingSchedules) return
    const activeCount = schedules.filter((schedule) => schedule.is_active).length
    if (activeCount === 0) {
      toast({
        title: "No active schedules",
        description: "There are no active schedules to delete.",
      })
      return
    }
    const confirmed = window.confirm(
      `Delete all ${activeCount} active scheduled scan${activeCount === 1 ? "" : "s"}? Future runs will be stopped. Completed audit reports are kept.`
    )
    if (!confirmed) return
    setBulkDeletingSchedules(true)
    try {
      const result = await AuditApiService.bulkDeactivateAuditSchedules()
      toast({
        title: "Schedules deleted",
        description: `Deactivated ${result.deactivated_count} scheduled scan${result.deactivated_count === 1 ? "" : "s"}.`,
      })
      await loadData()
    } catch (error) {
      console.error("Failed to delete all schedules:", error)
      toast({ title: "Failed to delete schedules", variant: "destructive" })
    } finally {
      setBulkDeletingSchedules(false)
    }
  }

  const handleRunNow = async (schedule: AuditSchedule) => {
    if (runningNowScheduleId === schedule.id) return
    setRunningNowScheduleId(schedule.id)
    try {
      await AuditApiService.runAuditScheduleNow(schedule.id)
      toast({
        title: "Audit started",
        description: "Scheduled audit triggered successfully.",
      })
      await loadData()
    } catch (error) {
      console.error("Failed to run schedule now:", error)
      toast({
        title: "Failed to trigger scheduled audit",
        description: "Please try again.",
        variant: "destructive",
      })
    } finally {
      setRunningNowScheduleId(null)
    }
  }

  const handleViewResult = (schedule: AuditSchedule) => {
    const sessionId = String(schedule.last_audit_session_id ?? "").trim()
    if (!sessionId) {
      toast({
        title: "No result yet",
        description: "This schedule has not produced an audit result yet.",
      })
      return
    }
    // Same frontend names as Manual Diagnose Result URLs:
    // launch → adobe_launch, gtm → gtm, aep_websdk → aep_websdk
    const auditType =
      normalizeAuditTypeValue(schedule.audit_type) ??
      backendTypeToFrontend(schedule.audit_type)
    navigate(
      buildAuditResultsPageUrl({
        projectId: schedule.project_id,
        auditSessionId: sessionId,
        auditType,
        skipLoading: true,
      })
    )
  }

  const clearScheduleFilters = () => {
    setScanTypeFilter("all")
    setStatusFilter("all-status")
    setScheduleTypeFilter("all")
  }

  const hasActiveFilters =
    scanTypeFilter !== "all" ||
    statusFilter !== "all-status" ||
    scheduleTypeFilter !== "all"

  const toggleColumnSort = (column: ScheduleSortColumn) => {
    if (sortColumn === column) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setSortColumn(column)
    setSortDirection(column === "website" || column === "scan" || column === "status" ? "asc" : "desc")
  }

  const filteredSchedules = useMemo(() => {
    const query = searchTerm.trim().toLowerCase()
    let rows = schedules.filter((schedule) => {
      if (scanTypeFilter !== "all") {
        const scan = String(schedule.scan_type ?? "page_scan")
        if (scan !== scanTypeFilter) return false
      }
      if (statusFilter !== "all-status") {
        if (scheduleStatusFilterKey(schedule) !== statusFilter) return false
      }
      if (scheduleTypeFilter !== "all") {
        if (schedule.schedule_type !== scheduleTypeFilter) return false
      }
      if (!query) return true
      const haystack = [
        schedule.project_name,
        `Project ${schedule.project_id}`,
        schedule.target_url,
        scanTypeLabel(schedule.scan_type ?? "page_scan"),
        schedulePlatformLabel(schedule),
        scheduleStatusLabel(schedule),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
      return haystack.includes(query)
    })

    if (sortColumn) {
      rows = [...rows].sort((a, b) => {
        const av = scheduleSortValue(a, sortColumn)
        const bv = scheduleSortValue(b, sortColumn)
        if (typeof av === "number" && typeof bv === "number") {
          return sortDirection === "asc" ? av - bv : bv - av
        }
        const cmp = String(av).localeCompare(String(bv), undefined, { sensitivity: "base" })
        return sortDirection === "asc" ? cmp : -cmp
      })
    }
    return rows
  }, [
    schedules,
    searchTerm,
    scanTypeFilter,
    statusFilter,
    scheduleTypeFilter,
    sortColumn,
    sortDirection,
  ])

  useEffect(() => {
    setCurrentPage(1)
  }, [searchTerm, scanTypeFilter, statusFilter, scheduleTypeFilter, sortColumn, sortDirection, pageSize])

  const totalPages = Math.max(1, Math.ceil(filteredSchedules.length / pageSize))
  const safePage = Math.min(currentPage, totalPages)
  const paginatedSchedules = useMemo(() => {
    const start = (safePage - 1) * pageSize
    return filteredSchedules.slice(start, start + pageSize)
  }, [filteredSchedules, safePage, pageSize])

  const scheduleTableHeadClass =
    "overflow-hidden text-ellipsis whitespace-nowrap border-b border-[#E5E7EB] px-4 py-3.5 text-left align-middle text-[14px] font-bold text-black"
  const scheduleTableCellClass =
    "overflow-hidden border-b border-[#E5E7EB] px-4 py-3.5 align-middle text-[14px]"

  const renderSortableHead = (label: string, column: ScheduleSortColumn, className?: string) => {
    const active = sortColumn === column
    return (
      <th className={cn(scheduleTableHeadClass, className)}>
        <button
          type="button"
          className="inline-flex max-w-full items-center gap-1 overflow-hidden text-ellipsis"
          onClick={() => toggleColumnSort(column)}
          title={`Sort by ${label}`}
        >
          {label}
          {!active && <ArrowUpDown className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-400" />}
          {active && sortDirection === "asc" && (
            <ArrowUp className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-600" />
          )}
          {active && sortDirection === "desc" && (
            <ArrowDown className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-600" />
          )}
        </button>
      </th>
    )
  }

  return (
    <div className="flex min-h-full min-w-0 flex-1 flex-col bg-white">
      <div className="max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">Schedule</h2>
          <p className="text-sm text-[#5F6368]">
            Diagnose a site, pick a platform, then create one-time or recurring audits. Completed runs
            appear on Audit.
          </p>
        </div>
        {canRunAuditUser && (
          showCreate ? (
            <Button
              variant="outline"
              className="rounded-md border-[#E5E7EB] bg-white shadow-none hover:bg-[#F9FAFB]"
              onClick={() => {
                setShowCreate(false)
                resetCreateForm()
              }}
            >
              Cancel
            </Button>
          ) : (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="mr-2 h-4 w-4" />
              Create Schedule
            </Button>
          )
        )}
      </div>

      {showCreate && canRunAuditUser && (
        <Card className="rounded-lg border border-[#E5E7EB] bg-white shadow-sm">
          <CardHeader>
            <CardTitle className="text-base">Create Schedule</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="space-y-2">
              <label className="text-sm font-medium">
                Website URL <span className="text-red-500">*</span>
              </label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  value={targetUrl}
                  onChange={(e) => handleUrlChange(e.target.value)}
                  placeholder="https://example.com"
                  disabled={diagnoseStatus === "preparing" || diagnoseStatus === "scanning"}
                  className="flex-1"
                />
                <div className="flex gap-2">
                  {diagnoseStatus === "ready" || diagnoseStatus === "no_tools" ? (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => void handleDiagnose(true)}
                    >
                      <ScanSearch className="mr-2 h-4 w-4" />
                      Re-scan
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      onClick={() => void handleDiagnose(false)}
                      disabled={
                        !targetUrl.trim() ||
                        diagnoseStatus === "preparing" ||
                        diagnoseStatus === "scanning"
                      }
                    >
                      {diagnoseStatus === "preparing" ? (
                        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      ) : (
                        <ScanSearch className="mr-2 h-4 w-4" />
                      )}
                      Diagnose
                    </Button>
                  )}
                </div>
              </div>
              <p className="text-xs text-muted-foreground">{matchedHint}</p>
              {diagnoseStatus === "ready" && toolOptions.length > 0 ? (
                <p className="text-xs text-emerald-700">
                  Platforms ready: {toolOptions.map((o) => o.label).join(", ")}
                </p>
              ) : null}
              {diagnoseStatus === "no_tools" ? (
                <p className="text-xs text-amber-700">
                  No supported analytics platforms detected. Re-scan after implementing analytics.
                </p>
              ) : null}
              {diagnoseStatus === "failed" ? (
                <p className="text-xs text-red-600">Diagnose failed. Check the URL and try again.</p>
              ) : null}
            </div>

            {diagnoseStatus === "scanning" && diagnosedProject ? (
              <div className="rounded-lg border bg-muted/30 p-3">
                <SmartScanStep
                  key={scanKey}
                  projectId={Number(diagnosedProject.id)}
                  url={ensureScanUrl(targetUrl) || diagnosedProject.project_domain_url}
                  onComplete={handleSmartScanComplete}
                  onCancelled={handleSmartScanCancelled}
                />
              </div>
            ) : null}

            {canConfigureSchedule ? (
              <div className="space-y-4">
                {createStep === "tool" ? (
                  <div className="space-y-2">
                    <label className="text-sm font-medium">
                      Selected tool <span className="text-red-500">*</span>
                    </label>
                    <p className="text-xs text-muted-foreground">
                      Choose which detected platform this schedule should audit.
                    </p>
                    <select
                      className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                      value={auditType}
                      onChange={(e) => setAuditType(e.target.value)}
                    >
                      {toolOptions.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}

                {createStep === "scan" ? (
                  <div className="space-y-3">
                    <ScanTypePicker
                      value={scanType}
                      onChange={applyScanTypeChange}
                      required
                    />

                    {scanType === SCAN_TYPE_PAGE ? (
                      <div className="space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-3">
                        <p className="text-xs font-semibold text-gray-900">Pages to include</p>
                        <RadioGroup
                          value={pageScanMode}
                          onValueChange={(v) => {
                            setPageScanMode(v as PageScanMode)
                            setManualUrlError("")
                          }}
                          className="space-y-1.5"
                        >
                          <label
                            htmlFor="schedule-page-scan-single"
                            className={cn(
                              "flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2",
                              pageScanMode === "single"
                                ? "border-[#249E5E] bg-white"
                                : "border-transparent bg-white/60 hover:border-gray-200"
                            )}
                          >
                            <RadioGroupItem
                              value="single"
                              id="schedule-page-scan-single"
                              className="mt-0.5 h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
                            />
                            <div>
                              <div className="text-xs font-medium text-gray-900">Current page</div>
                              <p className="text-[11px] text-gray-500">
                                Audit only the diagnosed entry URL
                              </p>
                            </div>
                          </label>
                          <label
                            htmlFor="schedule-page-scan-manual"
                            className={cn(
                              "flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2",
                              pageScanMode === "manual_entry"
                                ? "border-[#249E5E] bg-white"
                                : "border-transparent bg-white/60 hover:border-gray-200"
                            )}
                          >
                            <RadioGroupItem
                              value="manual_entry"
                              id="schedule-page-scan-manual"
                              className="mt-0.5 h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
                            />
                            <div>
                              <div className="text-xs font-medium text-gray-900">
                                Select pages (up to {PAGE_SCAN_MAX_URLS})
                              </div>
                              <p className="text-[11px] text-gray-500">
                                Enter URLs to include for this scheduled Page Scan
                              </p>
                            </div>
                          </label>
                        </RadioGroup>
                        <div className="rounded-md border border-blue-200 bg-blue-50 p-2.5 text-[11px] text-blue-900">
                          Scheduled Page Scan checks selected pages only. It does not crawl the rest
                          of the site.
                        </div>
                        {pageScanMode === "manual_entry" ? (
                          <ManualUrlEntryPanel
                            baseUrl={withUrlScheme(targetUrl)}
                            maxUrls={PAGE_SCAN_MAX_URLS}
                            allowAnyDomain={false}
                            urls={manualUrls}
                            onUrlsChange={setManualUrls}
                            errorMessage={manualUrlError}
                            onErrorMessageChange={setManualUrlError}
                            panelRef={manualEntryUploadRef}
                          />
                        ) : null}
                      </div>
                    ) : null}

                    {scanType === SCAN_TYPE_DEEP ? (
                      <div className="space-y-4 text-left">
                        <div>
                          <p className="text-base font-semibold text-[#202124]">Interaction catalog</p>
                          <p className="mt-0.5 text-sm text-[#6B7280]">
                            Choose which interactions to include for Deep Scan.
                          </p>
                        </div>
                        <RadioGroup
                          value={scopeMode}
                          onValueChange={(value) => {
                            const mode = value as AuditInteractionScopeMode
                            setScopeMode(mode)
                            void refreshCatalogScope(mode, selectedTierKeys, { autoSelect: true })
                          }}
                          className="grid grid-cols-1 gap-3 sm:grid-cols-2"
                        >
                          <label
                            htmlFor="schedule-deep-scope-default"
                            className={cn(
                              "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                              scopeMode === "default"
                                ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                                : "border-[#E5E7EB] hover:border-[#198754]/40"
                            )}
                          >
                            <RadioGroupItem
                              value="default"
                              id="schedule-deep-scope-default"
                              className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                            />
                            <div className="min-w-0 text-left">
                              <div className="text-sm font-semibold text-[#202124]">Default audit</div>
                              <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                                Use all enabled Default interactions from Settings
                              </p>
                            </div>
                          </label>
                          <div
                            role="button"
                            tabIndex={0}
                            onClick={() => {
                              if (scopeMode !== "tier") {
                                setScopeMode("tier")
                                void refreshCatalogScope("tier", selectedTierKeys, { autoSelect: true })
                              }
                            }}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault()
                                if (scopeMode !== "tier") {
                                  setScopeMode("tier")
                                  void refreshCatalogScope("tier", selectedTierKeys, { autoSelect: true })
                                }
                              }
                            }}
                            className={cn(
                              "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 text-left transition-all",
                              scopeMode === "tier"
                                ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                                : "border-[#E5E7EB] hover:border-[#198754]/40"
                            )}
                          >
                            <RadioGroupItem
                              value="tier"
                              id="schedule-deep-scope-tier"
                              className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                              onClick={(e) => e.stopPropagation()}
                            />
                            <div className="min-w-0 flex-1 space-y-3">
                              <div>
                                <div className="text-sm font-semibold text-[#202124]">
                                  Tier-based audit
                                </div>
                                <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                                  Pick one or more tiers and the interactions in each
                                </p>
                              </div>
                              {scopeMode === "tier" ? (
                                <div
                                  onClick={(e) => e.stopPropagation()}
                                  onKeyDown={(e) => e.stopPropagation()}
                                >
                                  <AuditMultiTierControls
                                    tiers={tierOptions}
                                    selectedTier={selectedTierKeys}
                                    activeTier={activeTierKey}
                                    onSelectedTiersChange={handleSelectedTiersChange}
                                    onActiveTierChange={setActiveTierKey}
                                    tierScopeCounts={Object.fromEntries(
                                      selectedTierKeys.map((key) => [
                                        key,
                                        (tierScopeByKey[key] || []).length,
                                      ])
                                    )}
                                    disabled={scopeLoading}
                                  />
                                </div>
                              ) : null}
                            </div>
                          </div>
                        </RadioGroup>
                        {scopeMode === "tier" ? (
                          scopeLoading ? (
                            <p className="text-sm text-[#6B7280]">Loading tier interactions…</p>
                          ) : (
                            <AuditWizardInteractionPicker
                              value={tierScopeByKey[activeTierKey] || []}
                              onChange={updateActiveTierInteractionScope}
                              auditType={auditType}
                              allowedKeys={tierCatalogByKey[activeTierKey] ?? []}
                            />
                          )
                        ) : null}
                        <div className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-3.5 py-2.5 text-xs text-[#1E40AF]">
                          Deep Scan includes interactions from the selected catalog automatically.
                        </div>
                        <p className="text-xs text-[#6B7280]">
                          {scopeLoading
                            ? "Loading interactions…"
                            : `${interactionScope.length} interaction(s) selected for this scan.`}
                        </p>
                      </div>
                    ) : null}
                  </div>
                ) : null}

                {createStep === "interactions" ? (
                  <div className="space-y-4">
                    <div className="space-y-4 text-left">
                      <div>
                        <p className="text-base font-semibold text-[#202124]">Interaction catalog</p>
                        <p className="mt-0.5 text-sm text-[#6B7280]">
                          Choose which interactions to validate.
                        </p>
                      </div>
                      <RadioGroup
                        value={scopeMode}
                        onValueChange={(value) => {
                          const mode = value as AuditInteractionScopeMode
                          setScopeMode(mode)
                          void refreshCatalogScope(mode, selectedTierKeys, { autoSelect: false })
                        }}
                        className="grid grid-cols-1 gap-3 sm:grid-cols-2"
                      >
                        <label
                          htmlFor="schedule-page-scope-default"
                          className={cn(
                            "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                            scopeMode === "default"
                              ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                              : "border-[#E5E7EB] hover:border-[#198754]/40"
                          )}
                        >
                          <RadioGroupItem
                            value="default"
                            id="schedule-page-scope-default"
                            className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                          />
                          <div className="min-w-0 text-left">
                            <div className="text-sm font-semibold text-[#202124]">Default audit</div>
                            <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                              Choose from enabled Default interactions.
                            </p>
                          </div>
                        </label>
                        <div
                          role="button"
                          tabIndex={0}
                          onClick={() => {
                            if (scopeMode !== "tier") {
                              setScopeMode("tier")
                              void refreshCatalogScope("tier", selectedTierKeys, { autoSelect: false })
                            }
                          }}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault()
                              if (scopeMode !== "tier") {
                                setScopeMode("tier")
                                void refreshCatalogScope("tier", selectedTierKeys, { autoSelect: false })
                              }
                            }
                          }}
                          className={cn(
                            "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 text-left transition-all",
                            scopeMode === "tier"
                              ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                              : "border-[#E5E7EB] hover:border-[#198754]/40"
                          )}
                        >
                          <RadioGroupItem
                            value="tier"
                            id="schedule-page-scope-tier"
                            className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                            onClick={(e) => e.stopPropagation()}
                          />
                          <div className="min-w-0 flex-1 space-y-3">
                            <div>
                              <div className="text-sm font-semibold text-[#202124]">
                                Tier-based audit
                              </div>
                              <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                                Select multiple tiers and pick interactions in each.
                              </p>
                            </div>
                            {scopeMode === "tier" ? (
                              <div
                                onClick={(e) => e.stopPropagation()}
                                onKeyDown={(e) => e.stopPropagation()}
                              >
                                <AuditMultiTierControls
                                  tiers={tierOptions}
                                  selectedTier={selectedTierKeys}
                                  activeTier={activeTierKey}
                                  onSelectedTiersChange={handleSelectedTiersChange}
                                  onActiveTierChange={setActiveTierKey}
                                  tierScopeCounts={Object.fromEntries(
                                    selectedTierKeys.map((key) => [
                                      key,
                                      (tierScopeByKey[key] || []).length,
                                    ])
                                  )}
                                  disabled={scopeLoading}
                                />
                              </div>
                            ) : null}
                          </div>
                        </div>
                      </RadioGroup>
                    </div>
                    {scopeLoading ? (
                      <p className="text-sm text-[#6B7280]">Loading interactions…</p>
                    ) : (
                      <AuditWizardInteractionPicker
                        value={
                          scopeMode === "tier"
                            ? tierScopeByKey[activeTierKey] || []
                            : interactionScope
                        }
                        onChange={
                          scopeMode === "tier"
                            ? updateActiveTierInteractionScope
                            : handleInteractionScopeChange
                        }
                        auditType={auditType}
                        allowedKeys={
                          scopeMode === "tier"
                            ? (tierCatalogByKey[activeTierKey] ?? [])
                            : catalogKeys ?? undefined
                        }
                      />
                    )}
                  </div>
                ) : null}

                {createStep === "timing" ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="space-y-1 md:col-span-2">
                      <p className="text-xs text-muted-foreground">
                        Tool:{" "}
                        <span className="font-medium text-gray-900">
                          {toolOptions.find((o) => o.value === auditType)?.label ?? auditType}
                        </span>
                        {" · "}
                        Scan:{" "}
                        <span className="font-medium text-gray-900">{scanTypeLabel(scanType)}</span>
                        {showsInteractionPicker(scanType) ? (
                          <>
                            {" · "}
                            Interactions:{" "}
                            <span className="font-medium text-gray-900">
                              {interactionScope.length}
                              {scopeMode === "tier"
                                ? ` · ${selectedTierKeys
                                    .map(
                                      (key) =>
                                        tierOptions.find((t) => t.key === key)?.name || key
                                    )
                                    .join(", ")}`
                                : " · Default"}
                            </span>
                          </>
                        ) : scanType === SCAN_TYPE_DEEP ? (
                          <>
                            {" · "}
                            Interactions:{" "}
                            <span className="font-medium text-gray-900">
                              Catalog ({interactionScope.length})
                              {scopeMode === "tier"
                                ? ` · ${selectedTierKeys
                                    .map(
                                      (key) =>
                                        tierOptions.find((t) => t.key === key)?.name || key
                                    )
                                    .join(", ")}`
                                : " · Default"}
                            </span>
                          </>
                        ) : null}
                      </p>
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm font-medium">
                        Schedule type <span className="text-red-500">*</span>
                      </label>
                      <select
                        className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
                        value={scheduleType}
                        onChange={(e) =>
                          setScheduleType(e.target.value as "once" | "interval_days")
                        }
                      >
                        <option value="once">One-time schedule</option>
                        <option value="interval_days">Recurring schedule</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm font-medium">
                        {scheduleType === "once" ? (
                          <>
                            Date & time <span className="text-red-500">*</span>
                          </>
                        ) : (
                          "First run (optional)"
                        )}
                      </label>
                      <Input
                        type="datetime-local"
                        value={runAt}
                        min={nowDateTimeInput()}
                        onChange={(e) => setRunAt(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm font-medium">
                        Interval (days)
                        {scheduleType === "interval_days" ? (
                          <span className="text-red-500"> *</span>
                        ) : null}
                      </label>
                      <Input
                        type="number"
                        min={1}
                        value={intervalDays}
                        disabled={scheduleType !== "interval_days"}
                        onChange={(e) => setIntervalDays(Number(e.target.value))}
                      />
                    </div>
                  </div>
                ) : null}

                <div className="flex items-center justify-between gap-2 pt-1">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={goWizardBack}
                    disabled={isFirstWizardStep}
                  >
                    <ChevronLeft className="mr-1 h-4 w-4" />
                    Back
                  </Button>
                  {isLastWizardStep ? (
                    <Button onClick={handleCreate} disabled={isSaving}>
                      {isSaving ? "Saving..." : "Create Schedule"}
                    </Button>
                  ) : (
                    <Button type="button" onClick={goWizardNext}>
                      Next
                      <ChevronRight className="ml-1 h-4 w-4" />
                    </Button>
                  )}
                </div>
              </div>
            ) : null}

            {!canConfigureSchedule ? (
              <div className="flex justify-end gap-2">
                <Button onClick={handleCreate} disabled>
                  Create Schedule
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>
      )}

      <div className="space-y-4 rounded-md bg-white shadow-sm">
        <div className="relative z-20">
          <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2">
              <h3 className="flex items-center gap-2 text-base font-semibold text-[#202124]">
                <CalendarDays className="h-4 w-4" />
                Scheduled audits
              </h3>
              <Badge variant="outline" className="rounded-md border-[#E5E7EB] text-[#5F6368]">
                {filteredSchedules.length}
                {filteredSchedules.length !== schedules.length
                  ? ` of ${schedules.length}`
                  : ""}{" "}
                total
              </Badge>
            </div>
            <div className="relative flex w-full items-center gap-2 sm:w-auto">
              {canRunAuditUser ? (
                <Button
                  type="button"
                  variant="outline"
                  className="h-10 shrink-0 gap-2 rounded-md border-[#E5E7EB] bg-white px-3 text-sm font-medium text-[#DC3545] shadow-none hover:bg-[#FEECEC]"
                  disabled={bulkDeletingSchedules}
                  onClick={() => void handleDeleteAllSchedules()}
                >
                  {bulkDeletingSchedules ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Trash2 className="h-4 w-4" strokeWidth={1.75} />
                  )}
                  Delete all
                </Button>
              ) : null}
              <div className="relative min-w-[200px] flex-1 sm:w-[280px] sm:flex-none">
                <Search
                  className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                  strokeWidth={1.5}
                />
                <Input
                  type="search"
                  placeholder="Search schedules..."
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
                      onClick={clearScheduleFilters}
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
                        Scan Type
                      </p>
                      {[
                        { value: "all", label: "All" },
                        { value: SCAN_TYPE_PAGE, label: scanTypeLabel(SCAN_TYPE_PAGE) },
                        { value: SCAN_TYPE_TAG, label: scanTypeLabel(SCAN_TYPE_TAG) },
                        { value: SCAN_TYPE_DEEP, label: scanTypeLabel(SCAN_TYPE_DEEP) },
                      ].map((option) => (
                        <label
                          key={option.value}
                          className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                        >
                          <Checkbox
                            checked={scanTypeFilter === option.value}
                            onCheckedChange={() => setScanTypeFilter(option.value)}
                            className="rounded-md"
                          />
                          {option.label}
                        </label>
                      ))}
                    </div>

                    <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:px-4">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Timing
                      </p>
                      {[
                        { value: "all", label: "All" },
                        { value: "once", label: "One-time" },
                        { value: "interval_days", label: "Recurring" },
                      ].map((option) => (
                        <label
                          key={option.value}
                          className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                        >
                          <Checkbox
                            checked={scheduleTypeFilter === option.value}
                            onCheckedChange={() => setScheduleTypeFilter(option.value)}
                            className="rounded-md"
                          />
                          {option.label}
                        </label>
                      ))}
                    </div>

                    <div className="space-y-3 sm:pl-4">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Status
                      </p>
                      {[
                        { value: "all-status", label: "All" },
                        { value: "running", label: "Running" },
                        { value: "completed", label: "Completed" },
                        { value: "failed", label: "Failed" },
                        { value: "cancelled", label: "Cancelled" },
                        { value: "scheduled", label: "Scheduled" },
                      ].map((option) => (
                        <label
                          key={option.value}
                          className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                        >
                          <Checkbox
                            checked={statusFilter === option.value}
                            onCheckedChange={() => setStatusFilter(option.value)}
                            className="rounded-md"
                          />
                          {option.label}
                        </label>
                      ))}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        {isLoading ? (
          <p className="py-8 text-center text-sm text-[#5F6368]">Loading schedules...</p>
        ) : null}
        {!isLoading && schedules.length === 0 ? (
          <p className="py-8 text-center text-sm text-[#5F6368]">
            No schedules yet. Create one to run audits automatically.
          </p>
        ) : null}
        {!isLoading && schedules.length > 0 && filteredSchedules.length === 0 ? (
          <p className="py-8 text-center text-sm text-[#5F6368]">
            No schedules match your search or filters.
          </p>
        ) : null}
        {!isLoading && filteredSchedules.length > 0 ? (
          <>
          <div className="relative z-0 w-full overflow-x-auto rounded-lg border border-[#E5E7EB] bg-white">
            <table className="w-full min-w-[720px] border-collapse">
              <thead>
                <tr className="bg-[#F3F4F6]">
                  {renderSortableHead("Website / Project", "website")}
                  {renderSortableHead("Scan", "scan")}
                  {renderSortableHead("Timing", "timing")}
                  {renderSortableHead("Status", "status")}
                  <th className={cn(scheduleTableHeadClass, "!text-center")}>
                    <div className="flex w-full justify-center">Actions</div>
                  </th>
                </tr>
              </thead>
              <tbody>
                {paginatedSchedules.map((schedule, rowIndex) => {
                  const zebraBg = rowIndex % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
                  const detail = scheduleStatusDetailText(schedule)
                  return (
                    <tr
                      key={schedule.id}
                      className={cn("group h-12 transition-colors hover:bg-[#F3F4F6]", zebraBg)}
                    >
                      <td className={scheduleTableCellClass}>
                        <div className="max-w-[280px] truncate font-medium text-[#202124]">
                          {schedule.project_name ?? `Project ${schedule.project_id}`}
                        </div>
                        <div className="max-w-[280px] truncate text-[14px] text-[#5F6368]">
                          {schedule.target_url}
                        </div>
                      </td>
                      <td className={scheduleTableCellClass}>
                        <div className="text-[14px] text-[#202124]">
                          {scanTypeLabel(schedule.scan_type ?? "page_scan")}
                        </div>
                        <div className="mt-1">
                          <Badge
                            variant="secondary"
                            className={cn(
                              "px-2.5 py-0.5 text-xs font-medium",
                              schedulePlatformBadgeClass(schedule.audit_type)
                            )}
                          >
                            {schedulePlatformLabel(schedule)}
                          </Badge>
                        </div>
                      </td>
                      <td className={scheduleTableCellClass}>
                        {schedule.schedule_type === "interval_days" ? (
                          <div className="text-[14px] text-[#202124]">
                            Every {schedule.interval_days ?? "—"} day(s)
                            <div className="text-[14px] text-[#5F6368]">
                              Next: {formatDateTime(schedule.next_run_at || schedule.run_at) || "—"}
                            </div>
                          </div>
                        ) : (
                          <div className="text-[14px] text-[#202124]">
                            One-time
                            <div className="text-[14px] text-[#5F6368]">
                              {formatDateTime(schedule.run_at || schedule.next_run_at) || "—"}
                            </div>
                          </div>
                        )}
                      </td>
                      <td className={cn(scheduleTableCellClass, "min-w-[280px]")}>
                        <div className="flex min-w-0 items-center gap-2">
                          <Badge
                            variant="secondary"
                            className={cn(
                              "shrink-0 px-2.5 py-0.5 text-xs font-medium",
                              scheduleStatusBadgeClass(schedule)
                            )}
                            title={detail ?? undefined}
                          >
                            {scheduleStatusLabel(schedule)}
                          </Badge>
                          {detail ? (
                            <span
                              className="whitespace-nowrap text-[14px] leading-none text-[#5F6368]"
                              title={detail}
                            >
                              {detail}
                            </span>
                          ) : null}
                        </div>
                        {schedule.last_run_at ? (
                          <div className="mt-1 text-[11px] text-[#5F6368]">
                            Last run: {formatDateTime(schedule.last_run_at) || "—"}
                          </div>
                        ) : null}
                      </td>
                      <td className={scheduleTableCellClass}>
                        <div className="flex w-full items-center justify-center gap-1.5">
                          <button
                            type="button"
                            className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#198754] transition-colors hover:bg-[#E9F8EF] disabled:cursor-not-allowed disabled:opacity-50"
                            disabled={!schedule.last_audit_session_id}
                            onClick={() => handleViewResult(schedule)}
                            title={
                              schedule.last_audit_session_id
                                ? "View audit result"
                                : "Result available after the schedule runs"
                            }
                            aria-label={
                              schedule.last_audit_session_id
                                ? "View audit result"
                                : "Result available after the schedule runs"
                            }
                          >
                            <Eye className="h-4 w-4" strokeWidth={1.75} />
                          </button>
                          {canRunAuditUser &&
                            !isScheduleRunning(schedule) &&
                            schedule.is_active && (
                              <button
                                type="button"
                                className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#E5E7EB] text-[#202124] transition-colors hover:bg-[#D1D5DB] disabled:cursor-not-allowed disabled:opacity-50"
                                disabled={runningNowScheduleId === schedule.id}
                                onClick={() => handleRunNow(schedule)}
                                title="Run this schedule now"
                                aria-label="Run this schedule now"
                              >
                                {runningNowScheduleId === schedule.id ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <Play className="h-3.5 w-3.5 fill-current" />
                                )}
                              </button>
                            )}
                          {canRunAuditUser &&
                            (isScheduleRunning(schedule) || schedule.is_active) && (
                              <button
                                type="button"
                                className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#FEE2E2] text-[#C62828] transition-colors hover:bg-[#FECACA] disabled:cursor-not-allowed disabled:opacity-50"
                                disabled={stoppingScheduleId === schedule.id}
                                onClick={() => handleStop(schedule)}
                                title={
                                  isScheduleRunning(schedule)
                                    ? "Stop the running scan"
                                    : "Deactivate this schedule"
                                }
                                aria-label={
                                  isScheduleRunning(schedule)
                                    ? "Stop the running scan"
                                    : "Deactivate this schedule"
                                }
                              >
                                {stoppingScheduleId === schedule.id ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <StopCircle className="h-4 w-4" />
                                )}
                              </button>
                            )}
                          {canRunAuditUser && schedule.is_active ? (
                            <button
                              type="button"
                              className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#FEECEC] text-[#DC3545] transition-colors hover:bg-[#FECACA] disabled:cursor-not-allowed disabled:opacity-50"
                              disabled={deletingScheduleId === schedule.id}
                              onClick={() => void handleDeleteSchedule(schedule)}
                              title="Delete this schedule"
                              aria-label="Delete this schedule"
                            >
                              {deletingScheduleId === schedule.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Trash2 className="h-3.5 w-3.5" strokeWidth={2} />
                              )}
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <ProjectPagination
            currentPage={safePage}
            totalPages={totalPages}
            totalCount={filteredSchedules.length}
            pageSize={pageSize}
            pageSizeOptions={SCHEDULE_PAGE_SIZE_OPTIONS}
            onPageChange={setCurrentPage}
            onPageSizeChange={(size) => {
              setPageSize(size)
              setCurrentPage(1)
            }}
          />
          </>
        ) : null}
      </div>
      </div>
    </div>
  )
}

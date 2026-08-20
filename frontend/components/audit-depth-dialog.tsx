"use client"

import { useState, useEffect, useMemo, useRef } from "react"
import { ExternalLink } from "lucide-react"
import { Link } from "react-router-dom"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { AuditConfigWizardHeader } from "@/components/ui/audit-config-wizard-header"
import { AuditConfigWizardFooter } from "@/components/ui/audit-config-wizard-footer"
import type { AuditConfigWizardPhase } from "@/components/ui/audit-config-wizard-stepper"
import { AuditWizardToolPicker } from "@/components/ui/audit-wizard-tool-picker"
import { ScanTypePicker } from "@/components/ui/scan-type-picker"
import { AuditWizardInteractionPicker } from "@/components/ui/audit-wizard-interaction-picker"
import {
  ensureAuditInteractionFiltersLoaded,
} from "@/lib/audit-interaction-filter-config"
import { getActiveFilterKeysSync } from "@/lib/audit-interaction-filter-taxonomy"
import {
  estimateAuditChecks,
  estimateAuditDuration,
  summarizeInteractionScopeLabels,
} from "@/lib/audit-cost-estimate"
import {
  buildAuditValidationSummary,
  resolveShowInfrastructureIssues,
} from "@/lib/audit-validation-scope"
import { ManualUrlEntryPanel, normalizeManualUrlList } from "@/components/manual-url-entry-panel"
import {
  formatDiagnosingDomain,
  mapWizardToolSelectionToAuditTypes,
  defaultToolSelectionFromDetected,
  normalizeWizardToolIds,
  resolveAuditWizardDetectedToolIds,
  GTM_GA4_WIZARD_TOOL_ID,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"
import {
  DEFAULT_DISCOVERY_MODE,
  type AuditType,
  type DiscoveryMode,
} from "@/lib/audit-api"
import { persistProjectSelectedToolsFromWizardIds } from "@/lib/project-analytics-tool"
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog"
import { cn } from "@/lib/utils"
import {
  SCAN_TYPE_DEEP,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_TAG,
  auditDepthForScanType,
  scanTypeAutoSelectsInteractions,
  scanTypeLabel,
  scanTypeRequiresInteractionStep,
  type PageScanMode,
  type ScanType,
} from "@/lib/scan-types"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { AuditMultiTierControls } from "@/components/ui/audit-multi-tier-controls"
import {
  flattenTierInteractionScope,
  loadAuditInteractionCatalog,
  type AuditInteractionScopeMode,
} from "@/lib/interaction-management"

export type { DiscoveryMode }

export type AuditDepthConfirmPayload = {
  depth: string
  scanType: ScanType
  auditType: string
  auditTypes?: AuditType[]
  interactionScope: string[]
  interactionScopeMode?: string
  interactionScopeTierKeys?: string[]
  interactionScopeByTier?: Record<string, string[]>
  showInfrastructureIssues: boolean
  discoveryMode?: DiscoveryMode
  urls?: string[]
  selectedToolIds?: AuditWizardToolId[]
}

interface AuditDepthDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (
    payload: AuditDepthConfirmPayload
  ) => void | boolean | Promise<void | boolean>
  readonly projectName?: string
  readonly projectId?: number
  readonly defaultAuditType?: AuditType
  readonly allowedAuditTypes?: AuditType[]
  readonly detectedToolsRaw?: string
  readonly projectAnalyticsTool?: string
  /** When true, auto-select detected tools on open (legacy behavior). */
  readonly preselectDetectedTools?: boolean
  readonly initialInteractionScope?: string[]
  readonly startStep?: 1 | 2 | 3 | 4 | 5
  readonly skipReviewStep?: boolean
  readonly baseUrl?: string
  readonly allowAnyDomain?: boolean
  readonly maxManualUrls?: number
  /** Pre-seed manual URL entry (e.g. re-audit from a prior URL list). */
  readonly initialManualUrls?: string[]
  /** Pre-select scan type on open. */
  readonly initialScanType?: ScanType
  /** Pre-select depth on open (legacy; prefer initialScanType). */
  readonly initialDepth?: string
  /** Fired when saving tools fails due to an existing domain+tool project. */
  readonly onDuplicateToolConflict?: () => void
  /** Fired when tools are persisted successfully (clears duplicate rollback). */
  readonly onToolPersistSuccess?: () => void
  /**
   * `dialog` — modal popup (default, e.g. Audit dashboard re-audit).
   * `inline` — step-by-step panel in-page (Diagnose / create-project flows).
   */
  readonly variant?: "dialog" | "inline"
}

type AuditWizardStep = 1 | 2 | 3 | 4 | 5

const PAGE_SCAN_MAX_URLS = 5

function getStepperPhase(
  step: AuditWizardStep,
  scanType: ScanType
): AuditConfigWizardPhase {
  if (step === 1) return 1
  if (step === 2) return 2
  if (scanTypeRequiresInteractionStep(scanType) && step === 3) return 3
  // Review or confirm after skipping interactions — mark Interactions complete.
  return 3
}

function defaultToolSelectionForAuditType(
  auditType: AuditType,
  detected: Set<AuditWizardToolId>
): AuditWizardToolId[] {
  if (auditType === "gtm" && detected.has(GTM_GA4_WIZARD_TOOL_ID)) {
    return [GTM_GA4_WIZARD_TOOL_ID]
  }
  if (auditType === "adobe_launch" && detected.has("adobe_analytics")) return ["adobe_analytics"]
  if (auditType === "aep_websdk" && detected.has("aep_websdk")) return ["aep_websdk"]
  const first = Array.from(detected).find(
    (id) => id === GTM_GA4_WIZARD_TOOL_ID || id === "adobe_analytics"
  )
  return first ? [first] : []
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

const NON_RELEVANT_TIER_KEY = "not_applicable"

function assignableAuditTiers(tiers: { key: string; name: string }[]) {
  return tiers.filter((tier) => tier.key !== NON_RELEVANT_TIER_KEY)
}

function TierCatalogSettingsHint() {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-3.5 py-2.5 text-xs text-[#1E40AF]">
      <span>Tier definitions are managed in Interaction Management Settings.</span>
      <Link
        to="/settings?tab=interactions"
        className="inline-flex items-center gap-1 font-medium text-[#1D4ED8] hover:underline"
      >
        View settings
        <ExternalLink className="h-3 w-3" />
      </Link>
    </div>
  )
}

export function AuditDepthDialog({
  open,
  onClose,
  onConfirm,
  projectName,
  projectId,
  defaultAuditType,
  allowedAuditTypes,
  detectedToolsRaw,
  projectAnalyticsTool,
  preselectDetectedTools = false,
  initialInteractionScope,
  startStep = 1,
  skipReviewStep = false,
  baseUrl = "",
  allowAnyDomain = false,
  maxManualUrls = 100,
  initialManualUrls,
  initialScanType,
  initialDepth,
  onDuplicateToolConflict,
  onToolPersistSuccess,
  variant = "dialog",
}: AuditDepthDialogProps) {
  const [step, setStep] = useState<AuditWizardStep>(startStep)
  const [selectedScanType, setSelectedScanType] = useState<ScanType>(
    initialScanType ?? SCAN_TYPE_PAGE
  )
  const [pageScanMode, setPageScanMode] = useState<PageScanMode>("single")
  const [selectedToolIds, setSelectedToolIds] = useState<AuditWizardToolId[]>([])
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
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [manualUrls, setManualUrls] = useState<string[]>([""])
  const [manualUrlError, setManualUrlError] = useState("")
  const manualEntryUploadRef = useRef<HTMLDivElement>(null)
  /** Bumps on each catalog request so stale default loads cannot wipe tier catalogs. */
  const catalogRequestIdRef = useRef(0)
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()

  const resolvedAllowedAuditTypes = useMemo(
    () =>
      Array.isArray(allowedAuditTypes) && allowedAuditTypes.length > 0
        ? Array.from(new Set(allowedAuditTypes))
        : (["adobe_launch", "aep_websdk", "gtm"] as AuditType[]),
    [allowedAuditTypes]
  )

  const detectedToolIds = useMemo(() => {
    return resolveAuditWizardDetectedToolIds({
      detectedToolsRaw,
      projectAnalyticsTool,
    })
  }, [detectedToolsRaw, projectAnalyticsTool])

  const auditTypes = useMemo(
    () =>
      mapWizardToolSelectionToAuditTypes(
        selectedToolIds,
        defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)
          ? defaultAuditType
          : resolvedAllowedAuditTypes[0] ?? "adobe_launch"
      ),
    [selectedToolIds, defaultAuditType, resolvedAllowedAuditTypes]
  )

  const auditType = auditTypes[0] ?? "adobe_launch"

  const needsInteractionStep = scanTypeRequiresInteractionStep(selectedScanType)
  const isPageManualEntry =
    selectedScanType === SCAN_TYPE_PAGE && pageScanMode === "manual_entry"
  const pageUrlLimit = Math.min(maxManualUrls, PAGE_SCAN_MAX_URLS)

  // Dynamic step count: Tool → Scan → [Interactions?] → [Review?]
  const interactionStepNumber = needsInteractionStep ? 3 : null
  let reviewStepNumber: number | null = null
  if (!skipReviewStep) {
    reviewStepNumber = needsInteractionStep ? 4 : 3
  }
  let totalSteps: number
  if (skipReviewStep) {
    totalSteps = needsInteractionStep ? 3 : 2
  } else {
    totalSteps = needsInteractionStep ? 4 : 3
  }

  const isReviewStep = reviewStepNumber !== null && step === reviewStepNumber
  const isInteractionStep =
    interactionStepNumber !== null && step === interactionStepNumber
  const isInteractionLastStep = isInteractionStep && step >= totalSteps
  const stepperPhase = getStepperPhase(step, selectedScanType)
  const diagnosingDomain = formatDiagnosingDomain(baseUrl, projectName)
  const wasOpenRef = useRef(false)

  useEffect(() => {
    if (!open) {
      wasOpenRef.current = false
      return
    }
    const justOpened = !wasOpenRef.current
    wasOpenRef.current = true
    if (!justOpened) return

    setStep(startStep)
    setScopeMode("default")
    setSelectedTierKeys(["tier_1"])
    setActiveTierKey("tier_1")
    setTierCatalogByKey({})
    setTierScopeByKey({})
    setCatalogKeys(null)
    setInteractionScope(initialInteractionScope?.length ? [...initialInteractionScope] : [])
    const seededUrls = (initialManualUrls ?? [])
      .map((u) => String(u ?? "").trim())
      .filter(Boolean)
      .slice(0, pageUrlLimit)
    setManualUrls(seededUrls.length > 0 ? seededUrls : [""])

    let scanType: ScanType = initialScanType ?? SCAN_TYPE_PAGE
    if (!initialScanType && initialDepth === "manual_entry") {
      scanType = SCAN_TYPE_PAGE
    } else if (!initialScanType && (initialDepth === "all" || initialDepth === "100")) {
      scanType = SCAN_TYPE_DEEP
    }
    setSelectedScanType(scanType)
    if (seededUrls.length > 0 || initialDepth === "manual_entry") {
      setPageScanMode("manual_entry")
    } else {
      setPageScanMode("single")
    }
    setManualUrlError("")

    const requestId = ++catalogRequestIdRef.current
    void (async () => {
      await ensureAuditInteractionFiltersLoaded()
      try {
        const { keys, tiers } = await loadCatalogInteractionKeys("default", ["tier_1"])
        if (requestId !== catalogRequestIdRef.current) return
        if (tiers.length) setTierOptions(tiers)
        setCatalogKeys(keys)
        if (scanTypeAutoSelectsInteractions(scanType)) {
          setInteractionScope(keys.length ? keys : resolveAllInteractionKeys())
        } else if (!initialInteractionScope?.length && keys.length) {
          // Page scan starts empty until the user picks; keep catalog for picker filter.
        }
      } catch (error) {
        if (requestId !== catalogRequestIdRef.current) return
        console.warn("Failed to load default interaction catalog", error)
        if (scanTypeAutoSelectsInteractions(scanType)) {
          setInteractionScope(resolveAllInteractionKeys())
        }
      }
    })()

    if (!preselectDetectedTools) {
      setSelectedToolIds([])
      return
    }

    const fallbackType =
      defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)
        ? defaultAuditType
        : resolvedAllowedAuditTypes[0] ?? "adobe_launch"
    const baseDetected = resolveAuditWizardDetectedToolIds({
      detectedToolsRaw,
      projectAnalyticsTool,
    })
    const defaultSelection = defaultToolSelectionFromDetected(baseDetected)
    setSelectedToolIds(
      normalizeWizardToolIds(
        defaultSelection.length > 0
          ? defaultSelection
          : defaultToolSelectionForAuditType(fallbackType, baseDetected)
      )
    )
  }, [
    open,
    startStep,
    initialInteractionScope,
    initialManualUrls,
    initialDepth,
    initialScanType,
    pageUrlLimit,
    preselectDetectedTools,
    defaultAuditType,
    resolvedAllowedAuditTypes,
    detectedToolsRaw,
    projectAnalyticsTool,
  ])

  // Quick-scan detection can land one render after the wizard opens; sync the
  // default multi-tool selection without clobbering manual picks.
  useEffect(() => {
    if (!open || !preselectDetectedTools || !detectedToolsRaw?.trim()) return
    setSelectedToolIds((prev) => {
      const detected = resolveAuditWizardDetectedToolIds({
        detectedToolsRaw,
        projectAnalyticsTool,
      })
      const defaultSelection = normalizeWizardToolIds(
        defaultToolSelectionFromDetected(detected)
      )
      if (defaultSelection.length === 0) return prev

      const normalizedPrev = normalizeWizardToolIds(prev)
      if (normalizedPrev.length === 0) return defaultSelection

      // Expand auto-preselect when more platforms arrive after a partial first pass.
      const prevIsSubsetOfDefault =
        normalizedPrev.length < defaultSelection.length &&
        normalizedPrev.every((id) => defaultSelection.includes(id))
      if (prevIsSubsetOfDefault) return defaultSelection

      return prev
    })
  }, [open, preselectDetectedTools, detectedToolsRaw, projectAnalyticsTool])

  useEffect(() => {
    if (step > totalSteps) {
      setStep(totalSteps as AuditWizardStep)
    }
  }, [step, totalSteps])

  useEffect(() => {
    if (!open || step !== 2 || !isPageManualEntry) return
    const timer = window.setTimeout(() => {
      manualEntryUploadRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })
    }, 150)
    return () => window.clearTimeout(timer)
  }, [open, step, isPageManualEntry])

  const refreshCatalogScope = async (
    mode: AuditInteractionScopeMode,
    selectedTier: string[],
    { autoSelect }: { autoSelect: boolean }
  ) => {
    const requestId = ++catalogRequestIdRef.current
    setScopeLoading(true)
    try {
      const selectedForScope = selectedTier.length ? selectedTier : ["tier_1"]
      const assignableKeys = assignableAuditTiers(tierOptions).map((tier) => tier.key)
      const tiersToLoad =
        mode === "tier"
          ? assignableKeys.length
            ? assignableKeys
            : ["tier_1", "tier_2", "tier_3"]
          : []
      const { keys, tiers, byTier } = await loadCatalogInteractionKeys(
        mode,
        tiersToLoad.length ? tiersToLoad : ["tier_1"]
      )
      if (requestId !== catalogRequestIdRef.current) return
      if (tiers.length) setTierOptions(tiers)
      setCatalogKeys(keys)
      if (mode === "tier") {
        setTierCatalogByKey(byTier)
        setTierScopeByKey((prev) => {
          const next: Record<string, string[]> = { ...emptyTierScopeMap(selectedForScope) }
          for (const tier of selectedForScope) {
            const catalog = byTier[tier] || []
            if (autoSelect) {
              next[tier] = [...catalog]
            } else {
              const prior = (prev[tier] || []).filter((key) => catalog.includes(key))
              next[tier] = prior
            }
          }
          const flat = flattenTierInteractionScope(selectedForScope, next)
          setInteractionScope(flat)
          return next
        })
        if (!selectedForScope.includes(activeTierKey)) {
          setActiveTierKey(selectedForScope[0] || "tier_1")
        }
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
      if (requestId !== catalogRequestIdRef.current) return
      console.warn("Failed to load interaction catalog scope", error)
      await ensureAuditInteractionFiltersLoaded()
      const fallback = resolveAllInteractionKeys()
      setCatalogKeys(mode === "default" ? fallback : [])
      if (mode === "tier") {
        setTierCatalogByKey(
          emptyTierScopeMap(selectedTier.length ? selectedTier : ["tier_1"])
        )
      }
      if (autoSelect && mode === "default") {
        setInteractionScope(fallback)
      }
    } finally {
      if (requestId === catalogRequestIdRef.current) {
        setScopeLoading(false)
      }
    }
  }

  const updateSelectedTiersInteractionScope = (keys: string[]) => {
    const selected = new Set(keys)
    setTierScopeByKey((prev) => {
      const next = { ...prev }
      for (const tier of selectedTierKeys) {
        const catalog = tierCatalogByKey[tier] || []
        next[tier] = catalog.filter((key) => selected.has(key))
      }
      setInteractionScope(flattenTierInteractionScope(selectedTierKeys, next))
      return next
    })
  }

  const matrixTiers = useMemo(() => assignableAuditTiers(tierOptions), [tierOptions])
  const tierCatalogCounts = useMemo(
    () =>
      Object.fromEntries(
        matrixTiers.map((tier) => [tier.key, (tierCatalogByKey[tier.key] || []).length])
      ),
    [matrixTiers, tierCatalogByKey]
  )
  const selectedTierCatalogTotal = useMemo(
    () =>
      selectedTierKeys.reduce(
        (sum, key) => sum + (tierCatalogByKey[key] || []).length,
        0
      ),
    [selectedTierKeys, tierCatalogByKey]
  )
  const selectedTierCatalogKeys = useMemo(
    () => flattenTierInteractionScope(selectedTierKeys, tierCatalogByKey),
    [selectedTierKeys, tierCatalogByKey]
  )

  const handleSelectedTiersChange = (nextTiers: string[]) => {
    setSelectedTierKeys(nextTiers)
    if (!nextTiers.includes(activeTierKey)) {
      setActiveTierKey(nextTiers[0] || "tier_1")
    }
    void refreshCatalogScope("tier", nextTiers, {
      autoSelect:
        scanTypeAutoSelectsInteractions(selectedScanType) &&
        selectedScanType === SCAN_TYPE_DEEP,
    })
  }

  const applyScanTypeChange = (scanType: ScanType) => {
    setSelectedScanType(scanType)
    setManualUrlError("")
    if (scanType === SCAN_TYPE_TAG) {
      setInteractionScope([])
      setPageScanMode("single")
      return
    }
    if (scanTypeAutoSelectsInteractions(scanType)) {
      void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: true })
      setPageScanMode("single")
      return
    }
    // Page Scan — keep existing scope or leave empty for user selection
    if (!initialInteractionScope?.length) {
      setInteractionScope([])
    }
    void refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: false })
  }

  const canAdvanceFromStep = (currentStep: number): boolean => {
    if (currentStep === 1) return selectedToolIds.length > 0
    if (currentStep === 2 && isPageManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: pageUrlLimit,
        baseUrl,
        allowAnyDomain,
      })
      return "urls" in result
    }
    if (
      currentStep === 2 &&
      selectedScanType === SCAN_TYPE_DEEP &&
      scopeMode === "tier"
    ) {
      return selectedTierKeys.length > 0 && interactionScope.length > 0
    }
    if (isInteractionStep) return interactionScope.length > 0
    return true
  }

  const persistWizardToolSelection = async (): Promise<boolean> => {
    if (!projectId || selectedToolIds.length === 0) return true
    try {
      await persistProjectSelectedToolsFromWizardIds(projectId, selectedToolIds)
      onToolPersistSuccess?.()
      return true
    } catch (error) {
      if (handleConflict(error)) {
        onDuplicateToolConflict?.()
        return false
      }
      console.warn("Failed to persist selected analytics tools:", error)
      return false
    }
  }

  const handleNext = async () => {
    if (isSubmitting) return
    if (step === 2 && isPageManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: pageUrlLimit,
        baseUrl,
        allowAnyDomain,
      })
      if ("error" in result) {
        setManualUrlError(result.error)
        return
      }
      setManualUrlError("")
      setManualUrls(result.urls)
    }
    setIsSubmitting(true)
    try {
      if (step === 1) {
        const saved = await persistWizardToolSelection()
        if (!saved) return
      }
      // Ensure Deep Scan has catalog interactions before leaving scan step
      if (step === 2 && scanTypeAutoSelectsInteractions(selectedScanType)) {
        if (scopeMode === "default" || interactionScope.length === 0) {
          await refreshCatalogScope(scopeMode, selectedTierKeys, { autoSelect: true })
        }
      }
      setStep((s) => Math.min(s + 1, totalSteps) as AuditWizardStep)
    } finally {
      setIsSubmitting(false)
    }
  }

  const resolveConfirmInteractionScope = async (): Promise<string[]> => {
    if (selectedScanType === SCAN_TYPE_TAG) return []
    if (scopeMode === "tier") {
      const flat = flattenTierInteractionScope(selectedTierKeys, tierScopeByKey)
      if (flat.length > 0) return flat
      try {
        const { byTier } = await loadCatalogInteractionKeys("tier", selectedTierKeys)
        return flattenTierInteractionScope(selectedTierKeys, byTier)
      } catch {
        return interactionScope
      }
    }
    if (scanTypeAutoSelectsInteractions(selectedScanType)) {
      try {
        const { keys } = await loadCatalogInteractionKeys("default", ["tier_1"])
        return keys.length > 0 ? keys : interactionScope
      } catch {
        await ensureAuditInteractionFiltersLoaded()
        const keys = resolveAllInteractionKeys()
        return keys.length > 0 ? keys : interactionScope
      }
    }
    return interactionScope
  }

  const handleConfirm = async () => {
    if (isSubmitting) return
    let urls: string[] | undefined
    if (isPageManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: pageUrlLimit,
        baseUrl,
        allowAnyDomain,
      })
      if ("error" in result) {
        setManualUrlError(result.error)
        setStep(2)
        return
      }
      urls = result.urls
    }

    setIsSubmitting(true)
    try {
      const saved = await persistWizardToolSelection()
      if (!saved) return

      const resolvedScope = await resolveConfirmInteractionScope()
      let byTierSnapshot = tierScopeByKey
      if (scopeMode === "tier") {
        const missing = selectedTierKeys.some((key) => !(tierScopeByKey[key] || []).length)
        if (missing) {
          try {
            const loaded = await loadCatalogInteractionKeys("tier", selectedTierKeys)
            byTierSnapshot = loaded.byTier
          } catch {
            byTierSnapshot = tierScopeByKey
          }
        }
      }
      const depth = auditDepthForScanType(
        selectedScanType,
        selectedScanType === SCAN_TYPE_PAGE ? pageScanMode : "single"
      )

      const result = await Promise.resolve(
        onConfirm({
          depth,
          scanType: selectedScanType,
          auditType,
          auditTypes,
          interactionScope: resolvedScope,
          ...(scopeMode === "tier"
            ? {
                interactionScopeMode: "tier" as const,
                interactionScopeTierKeys: selectedTierKeys,
                interactionScopeByTier: Object.fromEntries(
                  selectedTierKeys.map((key) => [key, [...(byTierSnapshot[key] || [])]])
                ),
              }
            : {}),
          showInfrastructureIssues: resolveShowInfrastructureIssues(
            resolvedScope,
            false,
            getActiveFilterKeysSync()
          ),
          discoveryMode: DEFAULT_DISCOVERY_MODE,
          urls,
          selectedToolIds,
        })
      )
      if (result === false) return
      onClose()
    } catch {
      // Keep wizard open so the user can retry after a failed start.
    } finally {
      setIsSubmitting(false)
    }
  }

  const estimateDepth = selectedScanType === SCAN_TYPE_DEEP ? "all" : "single"
  const estimatedChecks = estimateAuditChecks(interactionScope, estimateDepth)
  const estimatedDuration = estimateAuditDuration(interactionScope, estimateDepth)
  const scopeSummary = useMemo(
    () => summarizeInteractionScopeLabels(interactionScope, getActiveFilterKeysSync()),
    [interactionScope]
  )
  const validationSummary = useMemo(
    () =>
      buildAuditValidationSummary(
        auditType,
        interactionScope,
        scanTypeLabel(selectedScanType),
        getActiveFilterKeysSync(),
        false
      ),
    [auditType, interactionScope, selectedScanType]
  )

  let confirmDisabled = false
  if (
    selectedScanType !== SCAN_TYPE_TAG &&
    selectedScanType !== SCAN_TYPE_DEEP
  ) {
    confirmDisabled = interactionScope.length === 0
  }

  if (!open) {
    return <>{duplicateProjectDialog}</>
  }

  const wizardBody = (
    <div
      className={cn(
        "flex flex-1 flex-col",
        variant === "inline" ? "space-y-4" : "overflow-hidden px-6 pb-6 pt-6"
      )}
    >
      {variant === "dialog" ? (
        <AuditConfigWizardHeader
          diagnosingDomain={diagnosingDomain}
          activePhase={stepperPhase}
        />
      ) : (
        <div className="space-y-1 text-left">
          {diagnosingDomain ? (
            <h2 className="text-xl font-bold tracking-tight text-[#202124] sm:text-2xl">
              Diagnosing {diagnosingDomain}
            </h2>
          ) : null}
          <p className="text-xs text-[#6B7280]">
            Step {step} of {totalSteps} —{" "}
            <span
              className={
                step === 1 ? "font-semibold text-[#198754]" : undefined
              }
            >
              tool
            </span>
            {" → "}
            <span
              className={
                step === 2 ? "font-semibold text-[#198754]" : undefined
              }
            >
              scan
            </span>
            {needsInteractionStep ? (
              <>
                {" → "}
                <span
                  className={
                    step === 3 ? "font-semibold text-[#198754]" : undefined
                  }
                >
                  interactions
                </span>
              </>
            ) : null}
            {!skipReviewStep ? (
              <>
                {" → "}
                <span
                  className={
                    step === (needsInteractionStep ? 4 : 3)
                      ? "font-semibold text-[#198754]"
                      : undefined
                  }
                >
                  review
                </span>
              </>
            ) : null}
          </p>
        </div>
      )}

      <div
        className={cn(
          "space-y-3",
          variant === "dialog" ? "min-h-0 flex-1 overflow-y-auto py-5" : "py-1"
        )}
      >
        {step === 1 ? (
          <AuditWizardToolPicker
            selectedToolIds={selectedToolIds}
            detectedToolIds={detectedToolIds}
            onChange={setSelectedToolIds}
            maxSelections={3}
          />
        ) : null}

        {step === 2 ? (
          <div className="space-y-4">
            <ScanTypePicker value={selectedScanType} onChange={applyScanTypeChange} />
            {selectedScanType === SCAN_TYPE_DEEP ? (
              <div className="rounded-md border border-[#BBF7D0] bg-[#ECFDF5] px-3.5 py-2.5 text-xs text-[#166534]">
                Recommended: Deep Scan gives you the most accurate picture of your tracking health.
              </div>
            ) : null}

            {selectedScanType === SCAN_TYPE_PAGE ? (
              <div className="space-y-4 text-left">
                <div>
                  <p className="text-base font-semibold text-[#202124]">Which pages should we open?</p>
                  <p className="mt-0.5 text-sm text-[#6B7280]">
                    Page Scan only checks the URLs you pick. Choose the pages that matter for your reports.
                  </p>
                </div>
                <RadioGroup
                  value={pageScanMode}
                  onValueChange={(v) => setPageScanMode(v as PageScanMode)}
                  className="grid grid-cols-1 gap-3 sm:grid-cols-2"
                >
                  <label
                    htmlFor={`${variant}-page-scan-single`}
                    className={cn(
                      "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                      pageScanMode === "single"
                        ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                        : "border-[#E5E7EB] hover:border-[#198754]/40"
                    )}
                  >
                    <RadioGroupItem
                      value="single"
                      id={`${variant}-page-scan-single`}
                      className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                    />
                    <div className="min-w-0 text-left">
                      <div className="text-sm font-semibold text-[#202124]">This URL only</div>
                      <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                        Inspect tracking only on {diagnosingDomain ?? "this page"} — the page you just
                        entered.
                      </p>
                    </div>
                  </label>
                  <label
                    htmlFor={`${variant}-page-scan-manual`}
                    className={cn(
                      "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                      pageScanMode === "manual_entry"
                        ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                        : "border-[#E5E7EB] hover:border-[#198754]/40"
                    )}
                  >
                    <RadioGroupItem
                      value="manual_entry"
                      id={`${variant}-page-scan-manual`}
                      className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                    />
                    <div className="min-w-0 text-left">
                      <div className="text-sm font-semibold text-[#202124]">
                        Add up to {pageUrlLimit} URLs
                      </div>
                      <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                        Paste key pages (checkout, thank-you, login) so we can prove tracking there.
                      </p>
                    </div>
                  </label>
                </RadioGroup>
                {isPageManualEntry ? (
                  <ManualUrlEntryPanel
                    baseUrl={baseUrl}
                    maxUrls={pageUrlLimit}
                    allowAnyDomain={allowAnyDomain}
                    urls={manualUrls}
                    onUrlsChange={setManualUrls}
                    errorMessage={manualUrlError}
                    onErrorMessageChange={setManualUrlError}
                    panelRef={manualEntryUploadRef}
                  />
                ) : (
                  <div className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-3.5 py-2.5 text-xs text-[#1E40AF]">
                    We will not crawl the rest of the site.
                  </div>
                )}
              </div>
            ) : null}

            {selectedScanType === SCAN_TYPE_TAG ? (
              <div className="rounded-md border border-blue-200 bg-blue-50 p-2.5 text-xs text-blue-900">
                Tag Scan checks the live container only. You won&apos;t pick interactions. Continue
                to start.
              </div>
            ) : null}

            {selectedScanType === SCAN_TYPE_DEEP ? (
              <div className="space-y-4 text-left">
                <div>
                  <p className="text-base font-semibold text-[#202124]">
                    What should Deep Scan focus on?
                  </p>
                  <p className="mt-0.5 text-sm text-[#6B7280]">
                    We&apos;ll open known pages and run user actions (clicks, forms, journeys).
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
                    htmlFor={`${variant}-deep-scope-default`}
                    className={cn(
                      "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                      scopeMode === "default"
                        ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                        : "border-[#E5E7EB] hover:border-[#198754]/40"
                    )}
                  >
                    <RadioGroupItem
                      value="default"
                      id={`${variant}-deep-scope-default`}
                      className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                    />
                    <div className="min-w-0 text-left">
                      <div className="text-sm font-semibold text-[#202124]">Standard list</div>
                      <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                        Check every interaction already enabled in your settings.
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
                      id={`${variant}-deep-scope-tier`}
                      className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                      onClick={(e) => e.stopPropagation()}
                    />
                    <div className="min-w-0 flex-1 space-y-3">
                      <div>
                        <div className="text-sm font-semibold text-[#202124]">
                          By business priority
                        </div>
                        <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                          Focus on the tiers you select. We&apos;ll prioritize what matters most to
                          your business.
                        </p>
                      </div>
                      {scopeMode === "tier" ? (
                        <div
                          onClick={(e) => e.stopPropagation()}
                          onKeyDown={(e) => e.stopPropagation()}
                        >
                          <AuditMultiTierControls
                            variant="priority"
                            showActiveTabs={false}
                            tiers={matrixTiers}
                            selectedTier={selectedTierKeys}
                            activeTier={activeTierKey}
                            onSelectedTiersChange={handleSelectedTiersChange}
                            onActiveTierChange={setActiveTierKey}
                            catalogCounts={tierCatalogCounts}
                            tierScopeCounts={Object.fromEntries(
                              selectedTierKeys.map((key) => [
                                key,
                                (tierScopeByKey[key] || []).length,
                              ])
                            )}
                            disabled={scopeLoading}
                          />
                          <p className="mt-2 text-xs text-[#6B7280]">
                            Total interactions in selected tiers:{" "}
                            <span className="font-semibold text-[#202124]">
                              {selectedTierCatalogTotal}
                            </span>
                          </p>
                        </div>
                      ) : null}
                    </div>
                  </div>
                </RadioGroup>
                {scopeMode === "tier" ? <TierCatalogSettingsHint /> : null}
                {scopeMode === "tier" ? (
                  scopeLoading ? (
                    <p className="text-sm text-[#6B7280]">Loading tier interactions…</p>
                  ) : (
                    <AuditWizardInteractionPicker
                      value={flattenTierInteractionScope(selectedTierKeys, tierScopeByKey)}
                      onChange={updateSelectedTiersInteractionScope}
                      auditType={auditType}
                      allowedKeys={selectedTierCatalogKeys}
                    />
                  )
                ) : null}
                <div className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-3.5 py-2.5 text-xs text-[#1E40AF]">
                  These actions are included in Deep Scan automatically. You won&apos;t get a
                  separate interactions step.
                </div>
                <p className="text-xs text-[#6B7280]">
                  {scopeLoading
                    ? "Loading interactions…"
                    : `${interactionScope.length} interactions will be validated in this scan.`}
                </p>
              </div>
            ) : null}
          </div>
        ) : null}

        {isInteractionStep ? (
          <div className="space-y-5 text-left">
            <div className="space-y-3">
              <div>
                <p className="text-base font-semibold text-[#202124]">
                  What should Page Scan check on the site?
                </p>
                <p className="mt-0.5 text-sm text-[#6B7280]">
                  We&apos;ll open known pages and try user actions (clicks, forms, journeys). Use
                  your standard list to start fast, or limit to business-priority tiers so the
                  scan spends time on what matters most.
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
                  htmlFor={`${variant}-page-scope-default`}
                  className={cn(
                    "flex cursor-pointer items-start gap-3 rounded-md border bg-white px-3.5 py-3 transition-all",
                    scopeMode === "default"
                      ? "border-[#198754] bg-[#F7FBF9] shadow-sm"
                      : "border-[#E5E7EB] hover:border-[#198754]/40"
                  )}
                >
                  <RadioGroupItem
                    value="default"
                    id={`${variant}-page-scope-default`}
                    className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                  />
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-[#202124]">Standard list</div>
                    <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                      Check every interaction already enabled in your settings.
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
                    id={`${variant}-page-scope-tier`}
                    className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                    onClick={(e) => e.stopPropagation()}
                  />
                  <div className="min-w-0 flex-1 space-y-3">
                    <div>
                      <div className="text-sm font-semibold text-[#202124]">
                        By business priority
                      </div>
                      <p className="mt-0.5 text-xs leading-relaxed text-[#6B7280]">
                        Focus on the tiers you select. We&apos;ll prioritize what matters most to
                        your business.
                      </p>
                    </div>
                    {scopeMode === "tier" ? (
                      <div
                        onClick={(e) => e.stopPropagation()}
                        onKeyDown={(e) => e.stopPropagation()}
                      >
                        <AuditMultiTierControls
                          variant="priority"
                          showActiveTabs={false}
                          tiers={matrixTiers}
                          selectedTier={selectedTierKeys}
                          activeTier={activeTierKey}
                          onSelectedTiersChange={handleSelectedTiersChange}
                          onActiveTierChange={setActiveTierKey}
                          catalogCounts={tierCatalogCounts}
                          tierScopeCounts={Object.fromEntries(
                            selectedTierKeys.map((key) => [
                              key,
                              (tierScopeByKey[key] || []).length,
                            ])
                          )}
                          disabled={scopeLoading}
                        />
                        <p className="mt-2 text-xs text-[#6B7280]">
                          Total interactions in selected tiers:{" "}
                          <span className="font-semibold text-[#202124]">
                            {selectedTierCatalogTotal}
                          </span>
                        </p>
                      </div>
                    ) : null}
                  </div>
                </div>
              </RadioGroup>
              {scopeMode === "tier" ? <TierCatalogSettingsHint /> : null}
            </div>
            {scopeLoading ? (
              <p className="text-sm text-[#6B7280]">Loading interactions…</p>
            ) : (
              <AuditWizardInteractionPicker
                value={
                  scopeMode === "tier"
                    ? flattenTierInteractionScope(selectedTierKeys, tierScopeByKey)
                    : interactionScope
                }
                onChange={
                  scopeMode === "tier"
                    ? updateSelectedTiersInteractionScope
                    : setInteractionScope
                }
                auditType={auditType}
                allowedKeys={
                  scopeMode === "tier"
                    ? selectedTierCatalogKeys
                    : catalogKeys ?? undefined
                }
              />
            )}
          </div>
        ) : null}

        {isReviewStep ? (
          <div className="space-y-3 rounded-md border border-gray-200 bg-gray-50 p-4 text-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-gray-700">
              Review your selections
            </p>
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="font-medium text-gray-900">Platform:</span>{" "}
                {validationSummary.platformLabel}
                <p className="mt-0.5 text-xs text-gray-600">
                  Validates tracking for the selected platform.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setStep(1)}
                className="shrink-0 text-xs font-medium text-[#249E5E] hover:underline"
              >
                Edit
              </button>
            </div>
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="font-medium text-gray-900">Scan type:</span>{" "}
                {scanTypeLabel(selectedScanType)}
                <p className="mt-0.5 text-xs text-gray-600">
                  {(() => {
                    if (selectedScanType === SCAN_TYPE_TAG) {
                      return "Configuration assessment of deployed tag artifacts."
                    }
                    if (selectedScanType === SCAN_TYPE_DEEP) {
                      return "Site-wide runtime audit with all interactions."
                    }
                    return "Runtime audit of selected page(s) with chosen interactions."
                  })()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setStep(2)}
                className="shrink-0 text-xs font-medium text-[#249E5E] hover:underline"
              >
                Edit
              </button>
            </div>
            {selectedScanType !== SCAN_TYPE_TAG ? (
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1">
                  <span className="font-medium text-gray-900">Interactions:</span>{" "}
                  {selectedScanType === SCAN_TYPE_DEEP
                    ? `Catalog (${interactionScope.length})${
                        scopeMode === "tier"
                          ? ` · ${selectedTierKeys
                              .map(
                                (key) =>
                                  tierOptions.find((t) => t.key === key)?.name || key
                              )
                              .join(", ")}`
                          : " · Default"
                      }`
                    : scopeSummary}
                  {selectedScanType === SCAN_TYPE_PAGE ? (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-gray-600">
                      {validationSummary.interactionLabels.map((label) => (
                        <li key={label}>
                          <span className="font-medium text-gray-800">{label}</span> — interaction
                          checks on each selected page
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1 text-xs text-gray-600">
                      {scopeMode === "tier"
                        ? "Deep Scan covers the full site inventory using the selected tier interactions."
                        : "Interactions come from the Default catalog in Settings."}
                    </p>
                  )}
                </div>
                {needsInteractionStep ? (
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="shrink-0 text-xs font-medium text-[#249E5E] hover:underline"
                  >
                    Edit
                  </button>
                ) : null}
              </div>
            ) : (
              <div className="rounded-md border border-gray-200 bg-white p-2 text-xs text-gray-600">
                Interaction selection is not used for Tag Scan.
              </div>
            )}
            {selectedScanType === SCAN_TYPE_PAGE && isPageManualEntry ? (
              <div>
                <span className="font-medium text-gray-900">URLs:</span>{" "}
                {manualUrls.filter((u) => u.trim()).length} page
                {manualUrls.filter((u) => u.trim()).length !== 1 ? "s" : ""} selected
              </div>
            ) : null}
            {selectedScanType === SCAN_TYPE_PAGE && pageScanMode === "single" ? (
              <div>
                <span className="font-medium text-gray-900">Pages:</span> Current page only
              </div>
            ) : null}
            {selectedScanType !== SCAN_TYPE_PAGE || !isPageManualEntry ? (
              <>
                <div>
                  <span className="font-medium text-gray-900">Estimated checks:</span> ~
                  {estimatedChecks}
                </div>
                <div>
                  <span className="font-medium text-gray-900">Estimated duration:</span>{" "}
                  {estimatedDuration}
                </div>
              </>
            ) : null}
          </div>
        ) : null}
      </div>

      <AuditConfigWizardFooter
        variant={isInteractionLastStep ? "interaction" : "default"}
        showSkip={step === 1}
        showBack={step > 1 && !isInteractionLastStep}
        isLastStep={step >= totalSteps && !isInteractionLastStep}
        continueLabel={
          step === 1
            ? "Continue to scan depth"
            : step === 2 && selectedScanType === SCAN_TYPE_PAGE
              ? "Continue to interactions"
              : "Continue"
        }
        confirmLabel={
          selectedScanType === SCAN_TYPE_TAG
            ? "Start Tag Scan"
            : selectedScanType === SCAN_TYPE_DEEP
              ? "Start Deep Scan"
              : "Start audit"
        }
        continueDisabled={!canAdvanceFromStep(step)}
        confirmDisabled={confirmDisabled || !canAdvanceFromStep(step)}
        isLoading={isSubmitting}
        loadingLabel={
          isInteractionStep || isInteractionLastStep ? "Starting…" : "Working…"
        }
        onSkip={onClose}
        onBack={() => setStep((s) => (s - 1) as AuditWizardStep)}
        onContinue={() => {
          void handleNext()
        }}
        onConfirm={() => {
          void handleConfirm()
        }}
      />
    </div>
  )

  if (variant === "inline") {
    return (
      <>
        <div className="rounded-md border border-gray-200 bg-white p-5 shadow-md space-y-1">
          {wizardBody}
        </div>
        {duplicateProjectDialog}
      </>
    )
  }

  return (
    <>
      <Dialog
        open={open}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) onClose()
        }}
      >
        <DialogContent
          className={cn(
            "flex max-h-[95vh] flex-col gap-0 overflow-hidden p-0 [&>button]:right-5 [&>button]:top-5 [&>button]:rounded-md [&>button]:border [&>button]:border-gray-200 [&>button]:bg-white [&>button]:p-2 [&>button]:opacity-100",
            isInteractionStep ? "sm:max-w-[860px]" : "sm:max-w-[720px]"
          )}
        >
          <DialogTitle className="sr-only">Configure audit</DialogTitle>
          {wizardBody}
        </DialogContent>
      </Dialog>
      {duplicateProjectDialog}
    </>
  )
}

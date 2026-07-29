"use client"

import { useState, useEffect, useMemo, useRef } from "react"
import { Dialog, DialogContent } from "@/components/ui/dialog"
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

export type { DiscoveryMode }

export type AuditDepthConfirmPayload = {
  depth: string
  scanType: ScanType
  auditType: string
  auditTypes?: AuditType[]
  interactionScope: string[]
  showInfrastructureIssues: boolean
  discoveryMode?: DiscoveryMode
  urls?: string[]
  selectedToolIds?: AuditWizardToolId[]
}

interface AuditDepthDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (payload: AuditDepthConfirmPayload) => void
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
}: AuditDepthDialogProps) {
  const [step, setStep] = useState<AuditWizardStep>(startStep)
  const [selectedScanType, setSelectedScanType] = useState<ScanType>(
    initialScanType || SCAN_TYPE_PAGE
  )
  const [pageScanMode, setPageScanMode] = useState<PageScanMode>("single")
  const [selectedToolIds, setSelectedToolIds] = useState<AuditWizardToolId[]>([])
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [showInfrastructureIssues, setShowInfrastructureIssues] = useState(false)
  const [manualUrls, setManualUrls] = useState<string[]>([""])
  const [manualUrlError, setManualUrlError] = useState("")
  const manualEntryUploadRef = useRef<HTMLDivElement>(null)
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()

  const resolvedAllowedAuditTypes = useMemo(
    () =>
      Array.isArray(allowedAuditTypes) && allowedAuditTypes.length > 0
        ? Array.from(new Set(allowedAuditTypes))
        : (["adobe_launch", "aep_websdk", "gtm"] as AuditType[]),
    [allowedAuditTypes]
  )

  const detectedToolIds = useMemo(() => {
    const detected = resolveAuditWizardDetectedToolIds({
      allowedAuditTypes: resolvedAllowedAuditTypes,
      detectedToolsRaw,
      projectAnalyticsTool,
    })
    return detected
  }, [
    resolvedAllowedAuditTypes,
    detectedToolsRaw,
    projectAnalyticsTool,
  ])

  const auditTypes = useMemo(
    () =>
      mapWizardToolSelectionToAuditTypes(
        selectedToolIds,
        defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)
          ? defaultAuditType
          : resolvedAllowedAuditTypes[0] || "adobe_launch"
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
  const reviewStepNumber = skipReviewStep
    ? null
    : needsInteractionStep
      ? 4
      : 3
  const totalSteps = skipReviewStep
    ? needsInteractionStep
      ? 3
      : 2
    : needsInteractionStep
      ? 4
      : 3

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
    setInteractionScope(initialInteractionScope?.length ? [...initialInteractionScope] : [])
    const seededUrls = (initialManualUrls ?? [])
      .map((u) => String(u || "").trim())
      .filter(Boolean)
      .slice(0, pageUrlLimit)
    setManualUrls(seededUrls.length > 0 ? seededUrls : [""])

    let scanType: ScanType = initialScanType || SCAN_TYPE_PAGE
    if (!initialScanType && initialDepth === "manual_entry") {
      scanType = SCAN_TYPE_PAGE
    } else if (!initialScanType && (initialDepth === "all" || initialDepth === "100")) {
      scanType = SCAN_TYPE_DEEP
    }
    setSelectedScanType(scanType)
    if (scanType === SCAN_TYPE_PAGE && initialDepth === "all") {
      setPageScanMode("all")
    } else if (seededUrls.length > 0 || initialDepth === "manual_entry") {
      setPageScanMode("manual_entry")
    } else {
      setPageScanMode("single")
    }
    setManualUrlError("")

    void ensureAuditInteractionFiltersLoaded().then(() => {
      if (scanTypeAutoSelectsInteractions(scanType)) {
        setInteractionScope(resolveAllInteractionKeys())
      }
    })

    if (!preselectDetectedTools) {
      setSelectedToolIds([])
      return
    }

    const fallbackType =
      defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)
        ? defaultAuditType
        : resolvedAllowedAuditTypes[0] || "adobe_launch"
    const baseDetected = resolveAuditWizardDetectedToolIds({
      allowedAuditTypes: resolvedAllowedAuditTypes,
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

  const applyScanTypeChange = (scanType: ScanType) => {
    setSelectedScanType(scanType)
    setManualUrlError("")
    if (scanType === SCAN_TYPE_TAG) {
      setInteractionScope([])
      setPageScanMode("single")
      return
    }
    if (scanTypeAutoSelectsInteractions(scanType)) {
      void ensureAuditInteractionFiltersLoaded().then(() => {
        setInteractionScope(resolveAllInteractionKeys())
      })
      setPageScanMode("single")
      return
    }
    // Page Scan — keep existing scope or leave empty for user selection
    if (!initialInteractionScope?.length) {
      setInteractionScope([])
    }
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
    if (step === 1) {
      const saved = await persistWizardToolSelection()
      if (!saved) return
    }
    // Ensure Deep Scan has all interactions before leaving scan step
    if (step === 2 && scanTypeAutoSelectsInteractions(selectedScanType)) {
      await ensureAuditInteractionFiltersLoaded()
      setInteractionScope(resolveAllInteractionKeys())
    }
    setStep((s) => Math.min(s + 1, totalSteps) as AuditWizardStep)
  }

  const resolveConfirmInteractionScope = async (): Promise<string[]> => {
    if (selectedScanType === SCAN_TYPE_TAG) return []
    if (scanTypeAutoSelectsInteractions(selectedScanType)) {
      await ensureAuditInteractionFiltersLoaded()
      const keys = resolveAllInteractionKeys()
      return keys.length > 0 ? keys : interactionScope
    }
    return interactionScope
  }

  const handleConfirm = async () => {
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

    const saved = await persistWizardToolSelection()
    if (!saved) return

    const resolvedScope = await resolveConfirmInteractionScope()
    const depth = auditDepthForScanType(
      selectedScanType,
      selectedScanType === SCAN_TYPE_PAGE ? pageScanMode : "single"
    )

    onConfirm({
      depth,
      scanType: selectedScanType,
      auditType,
      auditTypes,
      interactionScope: resolvedScope,
      showInfrastructureIssues: resolveShowInfrastructureIssues(
        resolvedScope,
        showInfrastructureIssues,
        getActiveFilterKeysSync()
      ),
      discoveryMode: DEFAULT_DISCOVERY_MODE,
      urls,
      selectedToolIds,
    })
    onClose()
  }

  const estimateDepth =
    selectedScanType === SCAN_TYPE_DEEP || pageScanMode === "all" ? "all" : "single"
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
        showInfrastructureIssues
      ),
    [auditType, interactionScope, selectedScanType, showInfrastructureIssues]
  )

  const confirmDisabled =
    selectedScanType === SCAN_TYPE_TAG
      ? false
      : selectedScanType === SCAN_TYPE_DEEP
        ? false
        : interactionScope.length === 0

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
          "flex max-h-[95vh] flex-col gap-0 overflow-hidden p-0 [&>button]:right-5 [&>button]:top-5 [&>button]:rounded-lg [&>button]:border [&>button]:border-gray-200 [&>button]:bg-white [&>button]:p-2 [&>button]:opacity-100",
          isInteractionStep ? "sm:max-w-[860px]" : "sm:max-w-[720px]"
        )}
      >
        <div className="flex flex-1 flex-col overflow-hidden px-6 pb-6 pt-6">
          <AuditConfigWizardHeader
            diagnosingDomain={diagnosingDomain}
            activePhase={stepperPhase}
          />

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto py-5">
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

                {selectedScanType === SCAN_TYPE_PAGE ? (
                  <div className="space-y-2 rounded-lg border border-gray-200 bg-gray-50 p-3">
                    <p className="text-xs font-semibold text-gray-900">Pages to include</p>
                    <RadioGroup
                      value={pageScanMode}
                      onValueChange={(v) => setPageScanMode(v as PageScanMode)}
                      className="space-y-1.5"
                    >
                      <label
                        htmlFor="page-scan-single"
                        className={cn(
                          "flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2",
                          pageScanMode === "single"
                            ? "border-[#249E5E] bg-white"
                            : "border-transparent bg-white/60 hover:border-gray-200"
                        )}
                      >
                        <RadioGroupItem
                          value="single"
                          id="page-scan-single"
                          className="mt-0.5 h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
                        />
                        <div>
                          <div className="text-xs font-medium text-gray-900">Current page</div>
                          <p className="text-[11px] text-gray-500">
                            Audit only the project entry URL
                          </p>
                        </div>
                      </label>
                      <label
                        htmlFor="page-scan-manual"
                        className={cn(
                          "flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2",
                          pageScanMode === "manual_entry"
                            ? "border-[#249E5E] bg-white"
                            : "border-transparent bg-white/60 hover:border-gray-200"
                        )}
                      >
                        <RadioGroupItem
                          value="manual_entry"
                          id="page-scan-manual"
                          className="mt-0.5 h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
                        />
                        <div>
                          <div className="text-xs font-medium text-gray-900">
                            Select pages (up to {pageUrlLimit})
                          </div>
                          <p className="text-[11px] text-gray-500">
                            Upload or paste specific URLs for this Page Scan
                          </p>
                        </div>
                      </label>
                      <label
                        htmlFor="page-scan-full"
                        className={cn(
                          "flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-2",
                          pageScanMode === "all"
                            ? "border-[#249E5E] bg-white"
                            : "border-transparent bg-white/60 hover:border-gray-200"
                        )}
                      >
                        <RadioGroupItem
                          value="all"
                          id="page-scan-full"
                          className="mt-0.5 h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
                        />
                        <div>
                          <div className="text-xs font-medium text-gray-900">Full site</div>
                          <p className="text-[11px] text-gray-500">
                            Crawl and audit discoverable pages site-wide. Interactions stay as you
                            select on the next step.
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
                        uploadInputId="configure-audit-url-upload"
                        uploadSectionRef={manualEntryUploadRef}
                      />
                    ) : null}
                  </div>
                ) : null}

                {selectedScanType === SCAN_TYPE_TAG ? (
                  <div className="rounded-md border border-blue-200 bg-blue-50 p-2.5 text-xs text-blue-900">
                    Tag Scan inspects deployed tag containers automatically. You will not be asked
                    to select interactions.
                  </div>
                ) : null}

                {selectedScanType === SCAN_TYPE_DEEP ? (
                  <div className="rounded-md border border-blue-200 bg-blue-50 p-2.5 text-xs text-blue-900">
                    Deep Scan includes every supported interaction by default. No manual interaction
                    selection is required.
                  </div>
                ) : null}
              </div>
            ) : null}

            {isInteractionStep ? (
              <AuditWizardInteractionPicker
                value={interactionScope}
                onChange={setInteractionScope}
                auditType={auditType}
                showInfrastructureIssues={showInfrastructureIssues}
                onShowInfrastructureIssuesChange={setShowInfrastructureIssues}
              />
            ) : null}

            {isReviewStep ? (
              <div className="space-y-3 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm">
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
                      {selectedScanType === SCAN_TYPE_TAG
                        ? "Configuration assessment of deployed tag artifacts."
                        : selectedScanType === SCAN_TYPE_DEEP
                          ? "Site-wide runtime audit with all interactions."
                          : pageScanMode === "all"
                            ? "Full-site runtime audit with your selected interactions."
                            : "Runtime audit of selected page(s) with chosen interactions."}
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
                        ? `All supported (${interactionScope.length})`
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
                          Every supported interaction is included automatically.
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
                {selectedScanType === SCAN_TYPE_PAGE && pageScanMode === "all" ? (
                  <div>
                    <span className="font-medium text-gray-900">Pages:</span> Full site crawl from
                    the project entry URL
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
            continueDisabled={!canAdvanceFromStep(step)}
            confirmDisabled={confirmDisabled}
            onSkip={onClose}
            onBack={() => setStep((s) => (s - 1) as AuditWizardStep)}
            onContinue={handleNext}
            onConfirm={handleConfirm}
          />
        </div>
      </DialogContent>
    </Dialog>
    {duplicateProjectDialog}
  </>
  )
}

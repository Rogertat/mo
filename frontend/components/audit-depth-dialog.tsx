"use client"

import { useState, useEffect, useMemo, useRef } from "react"
import { Dialog, DialogContent } from "@/components/ui/dialog"
import { AuditConfigWizardHeader } from "@/components/ui/audit-config-wizard-header"
import { AuditConfigWizardFooter } from "@/components/ui/audit-config-wizard-footer"
import type { AuditConfigWizardPhase } from "@/components/ui/audit-config-wizard-stepper"
import { AuditWizardToolPicker } from "@/components/ui/audit-wizard-tool-picker"
import { AuditWizardDepthPicker } from "@/components/ui/audit-wizard-depth-picker"
import { canAuditAnySite, getStoredUserRole } from "@/lib/user-roles"
import { AuditWizardInteractionPicker } from "@/components/ui/audit-wizard-interaction-picker"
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
  mapWizardToolSelectionToAuditType,
  mapWizardToolSelectionToAuditTypes,
  defaultToolSelectionFromDetected,
  normalizeWizardToolIds,
  resolveAuditWizardDetectedToolIds,
  GTM_GA4_WIZARD_TOOL_ID,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"
import {
  DEFAULT_DISCOVERY_MODE,
  AuditApiService,
  type AuditType,
  type DiscoveryMode,
} from "@/lib/audit-api"
import { persistProjectSelectedToolsFromWizardIds } from "@/lib/project-analytics-tool"
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog"
import { cn } from "@/lib/utils"

export type { DiscoveryMode }

export type AuditDepthConfirmPayload = {
  depth: string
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
  /** Pre-select depth on open (e.g. `manual_entry` for URL-list re-audits). */
  readonly initialDepth?: string
  /** Fired when saving tools fails due to an existing domain+tool project. */
  readonly onDuplicateToolConflict?: () => void
  /** Fired when tools are persisted successfully (clears duplicate rollback). */
  readonly onToolPersistSuccess?: () => void
}

type AuditWizardStep = 1 | 2 | 3 | 4 | 5

const DEPTH_LABELS: Record<string, string> = {
  single: "Single page",
  "10": "Quick (10 pages)",
  "25": "Focused (25 pages)",
  "50": "Standard (50 pages)",
  "100": "Deep (100 pages)",
  all: "Full site",
  manual_entry: "Manual URL entry",
}

function getStepperPhase(step: AuditWizardStep): AuditConfigWizardPhase {
  if (step === 1) return 1
  if (step === 2) return 2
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
  initialDepth,
  onDuplicateToolConflict,
  onToolPersistSuccess,
}: AuditDepthDialogProps) {
  const [step, setStep] = useState<AuditWizardStep>(startStep)
  const [selectedDepth, setSelectedDepth] = useState("single")
  const [selectedToolIds, setSelectedToolIds] = useState<AuditWizardToolId[]>([])
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [showInfrastructureIssues, setShowInfrastructureIssues] = useState(false)
  const [canChooseExtendedDepth, setCanChooseExtendedDepth] = useState<boolean>(false)
  const [manualUrls, setManualUrls] = useState<string[]>([""])
  const [manualUrlError, setManualUrlError] = useState("")
  const manualEntryUploadRef = useRef<HTMLDivElement>(null)
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()
  const [launcherDetection, setLauncherDetection] = useState<{
    adobe?: boolean
    gtm?: boolean
    aep?: boolean
  } | null>(null)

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
    if (launcherDetection?.adobe) detected.add("adobe_analytics")
    if (launcherDetection?.gtm) detected.add(GTM_GA4_WIZARD_TOOL_ID)
    if (launcherDetection?.aep) detected.add("aep_websdk")
    return detected
  }, [
    resolvedAllowedAuditTypes,
    detectedToolsRaw,
    projectAnalyticsTool,
    launcherDetection,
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

  const isManualEntry = selectedDepth === "manual_entry"
  const fullStepCount = 4
  const totalSteps = skipReviewStep ? fullStepCount - 1 : fullStepCount
  const isReviewStep = !skipReviewStep && step === 4
  const isInteractionStep = step === 3
  const isInteractionLastStep = isInteractionStep && step >= totalSteps
  const stepperPhase = getStepperPhase(step)
  const diagnosingDomain = formatDiagnosingDomain(baseUrl, projectName)
  // Only seed wizard state when the dialog opens. detectedToolIds can change mid-flow
  // (async detectLaunchers), and resetting step to 1 there sent users back to Tool after
  // they had already reached Interactions.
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
      .slice(0, maxManualUrls)
    setManualUrls(seededUrls.length > 0 ? seededUrls : [""])
    setSelectedDepth(
      initialDepth ||
        (seededUrls.length > 0 ? "manual_entry" : "single")
    )
    setManualUrlError("")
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
    maxManualUrls,
    preselectDetectedTools,
    defaultAuditType,
    resolvedAllowedAuditTypes,
    detectedToolsRaw,
    projectAnalyticsTool,
  ])

  useEffect(() => {
    if (!open || !baseUrl?.trim()) {
      setLauncherDetection(null)
      return
    }
    let cancelled = false
    void AuditApiService.detectLaunchers(baseUrl)
      .then((result) => {
        if (!cancelled) setLauncherDetection(result)
      })
      .catch(() => {
        if (!cancelled) setLauncherDetection(null)
      })
    return () => {
      cancelled = true
    }
  }, [open, baseUrl])

  useEffect(() => {
    try {
      const role = getStoredUserRole()
      setCanChooseExtendedDepth(canAuditAnySite(role))
    } catch {
      setCanChooseExtendedDepth(false)
    }
  }, [])

  useEffect(() => {
    if (canChooseExtendedDepth) return
    if (["50", "100", "all"].includes(selectedDepth)) {
      setSelectedDepth("25")
    }
    if (step > totalSteps) {
      setStep(totalSteps as AuditWizardStep)
    }
  }, [canChooseExtendedDepth, selectedDepth, step, totalSteps])

  useEffect(() => {
    if (!open || step !== 2 || selectedDepth !== "manual_entry") return
    const timer = window.setTimeout(() => {
      manualEntryUploadRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })
    }, 150)
    return () => window.clearTimeout(timer)
  }, [open, step, selectedDepth])

  const canAdvanceFromStep = (currentStep: number): boolean => {
    if (currentStep === 1) return selectedToolIds.length > 0
    if (currentStep === 2 && isManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: maxManualUrls,
        baseUrl,
        allowAnyDomain,
      })
      return "urls" in result
    }
    if (currentStep === 3) return interactionScope.length > 0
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
    if (step === 2 && isManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: maxManualUrls,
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
    setStep((s) => Math.min(s + 1, totalSteps) as AuditWizardStep)
  }

  const handleConfirm = async () => {
    let urls: string[] | undefined
    if (isManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: maxManualUrls,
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

    onConfirm({
      depth: selectedDepth,
      auditType,
      auditTypes,
      interactionScope,
      showInfrastructureIssues: resolveShowInfrastructureIssues(
        interactionScope,
        showInfrastructureIssues,
        getActiveFilterKeysSync()
      ),
      discoveryMode: DEFAULT_DISCOVERY_MODE,
      urls,
      selectedToolIds,
    })
    onClose()
  }

  const estimatedChecks = estimateAuditChecks(interactionScope, selectedDepth)
  const estimatedDuration = estimateAuditDuration(interactionScope, selectedDepth)
  const scopeSummary = useMemo(
    () => summarizeInteractionScopeLabels(interactionScope, getActiveFilterKeysSync()),
    [interactionScope]
  )
  const validationSummary = useMemo(
    () =>
      buildAuditValidationSummary(
        auditType,
        interactionScope,
        DEPTH_LABELS[selectedDepth] ?? selectedDepth,
        getActiveFilterKeysSync(),
        showInfrastructureIssues
      ),
    [auditType, interactionScope, selectedDepth, showInfrastructureIssues]
  )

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
              <div className="space-y-3">
                <AuditWizardDepthPicker
                  value={selectedDepth}
                  onChange={(depth) => {
                    setSelectedDepth(depth)
                    if (depth !== "manual_entry") {
                      setManualUrlError("")
                    }
                  }}
                  canChooseExtendedDepth={canChooseExtendedDepth}
                />
                {isManualEntry ? (
                  <ManualUrlEntryPanel
                    baseUrl={baseUrl}
                    maxUrls={maxManualUrls}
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
                      Validates tracking for the selected platform on every page.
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
                    <span className="font-medium text-gray-900">Depth:</span>{" "}
                    {validationSummary.depthLabel}
                    <p className="mt-0.5 text-xs text-gray-600">
                      The same platform and interaction validations repeat for each crawled URL.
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
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1">
                    <span className="font-medium text-gray-900">Interactions:</span> {scopeSummary}
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-gray-600">
                      {validationSummary.interactionLabels.map((label) => (
                        <li key={label}>
                          <span className="font-medium text-gray-800">{label}</span> — interaction
                          checks on each page at the selected depth
                        </li>
                      ))}
                    </ul>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStep(3)}
                    className="shrink-0 text-xs font-medium text-[#249E5E] hover:underline"
                  >
                    Edit
                  </button>
                </div>
                {validationSummary.includesPageLoad ? (
                  <div className="rounded-md border border-blue-200 bg-blue-50 p-2 text-xs text-blue-900">
                    <span className="font-medium">Page Load / infrastructure:</span>{" "}
                    {validationSummary.showPageLoadInfrastructure
                      ? "Platform infrastructure checks will run and appear in results."
                      : "Page Load checks will run but infrastructure rows will be hidden in results."}
                  </div>
                ) : (
                  <div className="rounded-md border border-gray-200 bg-white p-2 text-xs text-gray-600">
                    Page Load / infrastructure checks are <strong>not</strong> included. Select{" "}
                    <strong>Page Load</strong> on the Interactions step to add them.
                  </div>
                )}
                {selectedDepth !== "manual_entry" ? (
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
                ) : (
                  <div>
                    <span className="font-medium text-gray-900">URLs:</span>{" "}
                    {manualUrls.filter((u) => u.trim()).length} page
                    {manualUrls.filter((u) => u.trim()).length !== 1 ? "s" : ""} selected
                  </div>
                )}
              </div>
            ) : null}
          </div>

          <AuditConfigWizardFooter
            variant={isInteractionLastStep ? "interaction" : "default"}
            showSkip={step === 1}
            showBack={step > 1 && !isInteractionLastStep}
            isLastStep={step >= totalSteps && !isInteractionLastStep}
            continueDisabled={!canAdvanceFromStep(step)}
            confirmDisabled={interactionScope.length === 0}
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

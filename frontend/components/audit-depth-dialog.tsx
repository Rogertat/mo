"use client"

import { useState, useEffect, useMemo } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Label } from "@/components/ui/label"
import { FileSearch, Clock, Upload } from "lucide-react"
import { canAuditAnySite, getStoredUserRole } from "@/lib/user-roles"
import { InteractionScopePicker } from "@/components/interaction-scope-picker"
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

export type AuditDepthConfirmPayload = {
  depth: string
  auditType: string
  interactionScope: string[]
  showInfrastructureIssues: boolean
  discoveryMode?: DiscoveryMode
  urls?: string[]
}

export type DiscoveryMode = "off" | "inventory_only" | "prescriptive"

interface AuditDepthDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (payload: AuditDepthConfirmPayload) => void
  readonly projectName?: string
  readonly projectId?: number
  readonly defaultAuditType?: "adobe_launch" | "aep_websdk" | "gtm"
  readonly allowedAuditTypes?: Array<"adobe_launch" | "aep_websdk" | "gtm">
  readonly initialInteractionScope?: string[]
  /** When platform and/or interactions were chosen earlier (e.g. diagnostic dashboard), skip ahead. */
  readonly startStep?: 1 | 2 | 3 | 4 | 5
  /** When true, the final Review / Validation plan step is omitted. */
  readonly skipReviewStep?: boolean
  readonly baseUrl?: string
  readonly allowAnyDomain?: boolean
  readonly maxManualUrls?: number
}

const STEP_LABELS_STANDARD = ["Platform", "Interactions", "Depth", "Review"] as const
const STEP_LABELS_MANUAL = ["Platform", "Interactions", "Depth", "URLs", "Review"] as const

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

export function AuditDepthDialog({
  open,
  onClose,
  onConfirm,
  projectName,
  projectId,
  defaultAuditType,
  allowedAuditTypes,
  initialInteractionScope,
  startStep = 1,
  skipReviewStep = false,
  baseUrl = "",
  allowAnyDomain = false,
  maxManualUrls = 100,
}: AuditDepthDialogProps) {
  const [step, setStep] = useState<AuditWizardStep>(startStep)
  const [selectedDepth, setSelectedDepth] = useState("single")
  const [auditType, setAuditType] = useState<string>(defaultAuditType ?? "adobe_launch")
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [showInfrastructureIssues, setShowInfrastructureIssues] = useState(true)
  const [canChooseExtendedDepth, setCanChooseExtendedDepth] = useState<boolean>(false)
  const [manualUrls, setManualUrls] = useState<string[]>([""])
  const [manualUrlError, setManualUrlError] = useState("")
  const [discoveryMode, setDiscoveryMode] = useState<DiscoveryMode>("off")

  const isManualEntry = selectedDepth === "manual_entry"
  const fullStepCount = isManualEntry ? 5 : 4
  const totalSteps = skipReviewStep ? fullStepCount - 1 : fullStepCount
  const stepLabels = (isManualEntry ? STEP_LABELS_MANUAL : STEP_LABELS_STANDARD).slice(
    0,
    totalSteps
  )
  const isReviewStep =
    !skipReviewStep && (isManualEntry ? step === 5 : step === 4)
  const isUrlStep = isManualEntry && step === 4

  const resolvedAllowedAuditTypes = useMemo(
    () =>
      Array.isArray(allowedAuditTypes) && allowedAuditTypes.length > 0
        ? Array.from(new Set(allowedAuditTypes))
        : ["adobe_launch", "aep_websdk", "gtm"],
    [allowedAuditTypes]
  )
  const isPlatformLocked = resolvedAllowedAuditTypes.length === 1

  useEffect(() => {
    if (!open) {
      setStep(startStep)
      return
    }
    setStep(startStep)
    setInteractionScope([])
    setManualUrls([""])
    setManualUrlError("")
    setDiscoveryMode("off")
    if (defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)) {
      setAuditType(defaultAuditType)
    } else {
      setAuditType(resolvedAllowedAuditTypes[0] || "adobe_launch")
    }
  }, [open, defaultAuditType, resolvedAllowedAuditTypes, startStep])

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

  const canAdvanceFromStep = (currentStep: number): boolean => {
    if (currentStep === 2) return interactionScope.length > 0
    if (isManualEntry && currentStep === 4) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: maxManualUrls,
        baseUrl,
        allowAnyDomain,
      })
      return "urls" in result
    }
    return true
  }

  const handleNext = () => {
    if (isUrlStep) {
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
    setStep((s) => Math.min(s + 1, totalSteps) as AuditWizardStep)
  }

  const handleConfirm = () => {
    let urls: string[] | undefined
    if (isManualEntry) {
      const result = normalizeManualUrlList(manualUrls, {
        maxUrls: maxManualUrls,
        baseUrl,
        allowAnyDomain,
      })
      if ("error" in result) {
        setManualUrlError(result.error)
        setStep(4)
        return
      }
      urls = result.urls
    }

    onConfirm({
      depth: selectedDepth,
      auditType,
      interactionScope,
      showInfrastructureIssues: resolveShowInfrastructureIssues(
        interactionScope,
        showInfrastructureIssues
      ),
      discoveryMode,
      urls,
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

  const platformLabel =
    auditType === "aep_websdk"
      ? "AEP Web SDK"
      : auditType === "gtm"
        ? "Google Tag Manager (GTM)"
        : "Adobe Launch"

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-lg max-h-[95vh] flex flex-col">
        <DialogHeader className="flex-shrink-0 pb-2">
          <div className="flex items-center gap-2">
            <div className="p-1 bg-blue-100 rounded-lg">
              <FileSearch className="h-4.25 w-4.25 text-blue-600" />
            </div>
            <div>
              <DialogTitle className="text-base">Configure diagnosis</DialogTitle>
              <DialogDescription className="text-xs mt-0.5">
                Step {step} of {totalSteps} — {stepLabels[step - 1]}
                {projectName ? ` · ${projectName}` : ""}
              </DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <div className="py-2 overflow-y-auto flex-1 min-h-0 space-y-3">
          {step === 1 && (
            <div>
              <Label className="text-sm font-medium mb-1.5 block">Audit platform</Label>
              {isPlatformLocked ? (
                <div className="rounded-lg border border-gray-200 p-2.5 bg-gray-50">
                  <div className="font-medium">{platformLabel}</div>
                </div>
              ) : (
                <RadioGroup value={auditType} onValueChange={setAuditType} className="space-y-2">
                  {resolvedAllowedAuditTypes.includes("adobe_launch") && (
                    <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5">
                      <RadioGroupItem value="adobe_launch" id="audit-launch" className="mt-0.5" />
                      <Label htmlFor="audit-launch" className="flex-1 cursor-pointer">
                        <div className="font-medium">Adobe Launch</div>
                      </Label>
                    </div>
                  )}
                  {resolvedAllowedAuditTypes.includes("aep_websdk") && (
                    <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5">
                      <RadioGroupItem value="aep_websdk" id="audit-aep" className="mt-0.5" />
                      <Label htmlFor="audit-aep" className="flex-1 cursor-pointer">
                        <div className="font-medium">AEP Web SDK</div>
                      </Label>
                    </div>
                  )}
                  {resolvedAllowedAuditTypes.includes("gtm") && (
                    <div className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5">
                      <RadioGroupItem value="gtm" id="audit-gtm" className="mt-0.5" />
                      <Label htmlFor="audit-gtm" className="flex-1 cursor-pointer">
                        <div className="font-medium">Google Tag Manager (GTM)</div>
                      </Label>
                    </div>
                  )}
                </RadioGroup>
              )}
            </div>
          )}

          {step === 2 && (
            <InteractionScopePicker
              value={interactionScope}
              onChange={setInteractionScope}
              auditType={auditType}
              showInfrastructureIssues={showInfrastructureIssues}
              onShowInfrastructureIssuesChange={setShowInfrastructureIssues}
            />
          )}

          {step === 3 && (
            <div>
              <Label className="text-sm font-medium mb-1.5 block">Audit depth</Label>
              <RadioGroup value={selectedDepth} onValueChange={setSelectedDepth} className="space-y-2">
                {[
                  { value: "single", label: "Single page", hint: "30 seconds – 1 minute" },
                  { value: "10", label: "Quick (10 pages)", hint: "5–10 minutes" },
                  { value: "25", label: "Focused (25 pages)", hint: "15–20 minutes" },
                  ...(canChooseExtendedDepth
                    ? [
                        { value: "50", label: "Standard (50 pages)", hint: "30–40 minutes" },
                        { value: "100", label: "Deep (100 pages)", hint: "about 1 hour" },
                        { value: "all", label: "Full site", hint: "depends on site size" },
                      ]
                    : []),
                  {
                    value: "manual_entry",
                    label: "Manual URL entry",
                    hint: "Upload Excel/CSV or paste URLs",
                  },
                ].map((item) => (
                  <div
                    key={item.value}
                    className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5"
                  >
                    <RadioGroupItem value={item.value} id={`depth-${item.value}`} className="mt-0.5" />
                    <Label htmlFor={`depth-${item.value}`} className="flex-1 cursor-pointer">
                      <div className="font-medium">{item.label}</div>
                      <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                        {item.value === "manual_entry" ? (
                          <Upload className="h-3 w-3" />
                        ) : (
                          <Clock className="h-3 w-3" />
                        )}
                        <span>{item.hint}</span>
                      </div>
                    </Label>
                  </div>
                ))}
              </RadioGroup>
              {(auditType === "adobe_launch" || auditType === "gtm") && (
                <div className="mt-4 rounded-lg border border-gray-200 p-3">
                  <Label className="text-sm font-medium mb-2 block">
                    Tracking prescription
                  </Label>
                  <RadioGroup
                    value={discoveryMode}
                    onValueChange={(value) => setDiscoveryMode(value as DiscoveryMode)}
                    className="space-y-2"
                  >
                    <div className="flex items-start space-x-2">
                      <RadioGroupItem value="off" id="discovery-off" className="mt-0.5" />
                      <Label htmlFor="discovery-off" className="flex-1 cursor-pointer text-sm">
                        <div className="font-medium">Legacy</div>
                        <div className="text-xs text-gray-500">
                          Standard audit checks only (no contract comparison).
                        </div>
                      </Label>
                    </div>
                    <div className="flex items-start space-x-2">
                      <RadioGroupItem value="inventory_only" id="discovery-inventory" className="mt-0.5" />
                      <Label htmlFor="discovery-inventory" className="flex-1 cursor-pointer text-sm">
                        <div className="font-medium">Discovery inventory</div>
                        <div className="text-xs text-gray-500">
                          Discover interactions and attach expected contracts without changing PASS/FAIL.
                        </div>
                      </Label>
                    </div>
                    <div className="flex items-start space-x-2">
                      <RadioGroupItem value="prescriptive" id="discovery-prescriptive" className="mt-0.5" />
                      <Label htmlFor="discovery-prescriptive" className="flex-1 cursor-pointer text-sm">
                        <div className="font-medium">Prescriptive audit</div>
                        <div className="text-xs text-gray-500">
                          Compare observed tracking to blueprint contracts (phone/WhatsApp MVP).
                        </div>
                      </Label>
                    </div>
                  </RadioGroup>
                </div>
              )}
            </div>
          )}

          {isUrlStep && (
            <ManualUrlEntryPanel
              baseUrl={baseUrl}
              maxUrls={maxManualUrls}
              allowAnyDomain={allowAnyDomain}
              urls={manualUrls}
              onUrlsChange={setManualUrls}
              errorMessage={manualUrlError}
              onErrorMessageChange={setManualUrlError}
              uploadInputId="configure-diagnosis-url-upload"
            />
          )}

          {isReviewStep && (
            <div className="space-y-3 rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm">
              <p className="text-xs font-medium text-gray-700 uppercase tracking-wide">
                Validation plan
              </p>
              <div>
                <span className="font-medium text-gray-900">Platform:</span>{" "}
                {validationSummary.platformLabel}
                <p className="text-xs text-gray-600 mt-0.5">
                  Validates tracking for the selected platform on every page.
                </p>
              </div>
              <div>
                <span className="font-medium text-gray-900">Interactions:</span> {scopeSummary}
                <ul className="mt-1.5 space-y-1 text-xs text-gray-600 list-disc pl-4">
                  {validationSummary.interactionLabels.map((label) => (
                    <li key={label}>
                      <span className="font-medium text-gray-800">{label}</span> — interaction
                      checks on each page at the selected depth
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <span className="font-medium text-gray-900">Depth:</span>{" "}
                {validationSummary.depthLabel}
                <p className="text-xs text-gray-600 mt-0.5">
                  The same platform and interaction validations repeat for each crawled URL.
                </p>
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
                    <span className="font-medium text-gray-900">Estimated checks:</span> ~{estimatedChecks}
                  </div>
                  <div>
                    <span className="font-medium text-gray-900">Estimated duration:</span> {estimatedDuration}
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
          )}
        </div>

        <DialogFooter className="flex-shrink-0 pt-2 gap-2 sm:justify-between">
          <Button variant="outline" onClick={onClose} size="sm">
            Cancel
          </Button>
          <div className="flex gap-2">
            {step > 1 ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setStep((s) => (s - 1) as AuditWizardStep)}
              >
                Back
              </Button>
            ) : null}
            {step < totalSteps ? (
              <Button
                size="sm"
                className="bg-green-600 hover:bg-green-700"
                disabled={!canAdvanceFromStep(step)}
                onClick={handleNext}
              >
                Next
              </Button>
            ) : (
              <Button
                size="sm"
                className="bg-green-600 hover:bg-green-700"
                disabled={interactionScope.length === 0}
                onClick={handleConfirm}
              >
                Start audit
              </Button>
            )}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

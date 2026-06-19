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
import { Checkbox } from "@/components/ui/checkbox"
import { Badge } from "@/components/ui/badge"
import { FileSearch, Clock } from "lucide-react"
import { canAuditAnySite, getStoredUserRole } from "@/lib/user-roles"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"
import {
  estimateAuditChecks,
  estimateAuditDuration,
  summarizeInteractionScopeLabels,
} from "@/lib/audit-cost-estimate"

export type AuditDepthConfirmPayload = {
  depth: string
  auditType: string
  interactionScope: string[]
  showInfrastructureIssues: boolean
}

interface AuditDepthDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly onConfirm: (payload: AuditDepthConfirmPayload) => void
  readonly projectName?: string
  readonly projectId?: number
  readonly defaultAuditType?: "adobe_launch" | "aep_websdk" | "gtm"
  readonly allowedAuditTypes?: Array<"adobe_launch" | "aep_websdk" | "gtm">
  readonly initialInteractionScope?: string[]
}

const STEP_LABELS = ["Platform", "Interactions", "Depth", "Review"]

export function AuditDepthDialog({
  open,
  onClose,
  onConfirm,
  projectName,
  projectId,
  defaultAuditType,
  allowedAuditTypes,
  initialInteractionScope,
}: AuditDepthDialogProps) {
  const [step, setStep] = useState(1)
  const [selectedDepth, setSelectedDepth] = useState("single")
  const [auditType, setAuditType] = useState<string>(defaultAuditType ?? "adobe_launch")
  const [interactionScope, setInteractionScope] = useState<string[]>([])
  const [filterOptions, setFilterOptions] = useState<AuditInteractionFilterKeySpec[]>([])
  const [showInfrastructureIssues, setShowInfrastructureIssues] = useState(true)
  const [canChooseExtendedDepth, setCanChooseExtendedDepth] = useState<boolean>(false)
  const [filtersLoading, setFiltersLoading] = useState(false)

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
      setStep(1)
      return
    }
    if (defaultAuditType && resolvedAllowedAuditTypes.includes(defaultAuditType)) {
      setAuditType(defaultAuditType)
    } else {
      setAuditType(resolvedAllowedAuditTypes[0] || "adobe_launch")
    }
  }, [open, defaultAuditType, resolvedAllowedAuditTypes])

  useEffect(() => {
    if (!open) return
    let cancelled = false
    setFiltersLoading(true)
    ;(async () => {
      try {
        await ensureAuditInteractionFiltersLoaded()
        const { getActiveFilterKeysSync } = await import("@/lib/audit-interaction-filter-taxonomy")
        const keys = getActiveFilterKeysSync()
        if (cancelled) return
        setFilterOptions(keys)
        const stored =
          initialInteractionScope && initialInteractionScope.length > 0
            ? initialInteractionScope
            : (() => {
                if (!projectId) return []
                try {
                  const raw = sessionStorage.getItem(`audit_interaction_scope_${projectId}`)
                  if (!raw) return []
                  const parsed = JSON.parse(raw) as unknown
                  return Array.isArray(parsed)
                    ? parsed.map((v) => String(v || "").trim()).filter(Boolean)
                    : []
                } catch {
                  return []
                }
              })()
        setInteractionScope(stored.length > 0 ? stored : keys.map((item) => item.key))
      } catch (error) {
        console.warn("Failed to load interaction filter options", error)
      } finally {
        if (!cancelled) setFiltersLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [open, projectId, initialInteractionScope])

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
  }, [canChooseExtendedDepth, selectedDepth])

  const toggleInteraction = (key: string) => {
    setInteractionScope((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]
    )
  }

  const selectAllInteractions = () => {
    setInteractionScope(filterOptions.map((item) => item.key))
  }

  const canAdvanceFromStep = (currentStep: number): boolean => {
    if (currentStep === 2) return interactionScope.length > 0
    return true
  }

  const handleConfirm = () => {
    if (projectId) {
      sessionStorage.setItem(
        `audit_interaction_scope_${projectId}`,
        JSON.stringify(interactionScope)
      )
    }
    onConfirm({
      depth: selectedDepth,
      auditType,
      interactionScope,
      showInfrastructureIssues,
    })
    onClose()
  }

  const estimatedChecks = estimateAuditChecks(interactionScope, selectedDepth)
  const estimatedDuration = estimateAuditDuration(interactionScope, selectedDepth)
  const scopeSummary = summarizeInteractionScopeLabels(interactionScope, filterOptions)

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
                Step {step} of 4 — {STEP_LABELS[step - 1]}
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
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <Label className="text-sm font-medium">Interaction types</Label>
                <div className="flex gap-2">
                  <Button type="button" variant="ghost" size="sm" className="h-7 text-xs" onClick={selectAllInteractions}>
                    Select all
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-7 text-xs"
                    onClick={() => setInteractionScope([])}
                  >
                    Clear
                  </Button>
                </div>
              </div>
              {filtersLoading ? (
                <p className="text-sm text-gray-500">Loading interaction types…</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {filterOptions.map((option) => {
                    const selected = interactionScope.includes(option.key)
                    return (
                      <Button
                        key={option.key}
                        type="button"
                        size="sm"
                        variant={selected ? "default" : "outline"}
                        className={
                          selected
                            ? "h-8 bg-primary text-white"
                            : "h-8 border-gray-300 bg-white text-gray-800"
                        }
                        onClick={() => toggleInteraction(option.key)}
                      >
                        {option.label}
                        {option.detection_status !== "ready" ? (
                          <Badge variant="outline" className="ml-1 text-[10px] px-1 py-0">
                            {option.detection_status}
                          </Badge>
                        ) : null}
                      </Button>
                    )
                  })}
                </div>
              )}
              {interactionScope.length === 0 ? (
                <p className="text-xs text-amber-700">Select at least one interaction type to continue.</p>
              ) : null}
            </div>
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
                ].map((item) => (
                  <div
                    key={item.value}
                    className="flex items-start space-x-2 rounded-lg border border-gray-200 p-2.5"
                  >
                    <RadioGroupItem value={item.value} id={`depth-${item.value}`} className="mt-0.5" />
                    <Label htmlFor={`depth-${item.value}`} className="flex-1 cursor-pointer">
                      <div className="font-medium">{item.label}</div>
                      <div className="flex items-center gap-1 mt-1 text-xs text-blue-600">
                        <Clock className="h-3 w-3" />
                        <span>{item.hint}</span>
                      </div>
                    </Label>
                  </div>
                ))}
              </RadioGroup>
            </div>
          )}

          {step === 4 && (
            <div className="space-y-3 rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm">
              <div>
                <span className="font-medium text-gray-900">Platform:</span> {platformLabel}
              </div>
              <div>
                <span className="font-medium text-gray-900">Interactions:</span> {scopeSummary}
              </div>
              <div>
                <span className="font-medium text-gray-900">Depth:</span> {selectedDepth}
              </div>
              <div>
                <span className="font-medium text-gray-900">Estimated checks:</span> ~{estimatedChecks}
              </div>
              <div>
                <span className="font-medium text-gray-900">Estimated duration:</span> {estimatedDuration}
              </div>
              <label className="flex items-center gap-2 pt-1">
                <Checkbox
                  checked={showInfrastructureIssues}
                  onCheckedChange={(checked) => setShowInfrastructureIssues(checked === true)}
                />
                <span>Show infrastructure / Page Load issues in results</span>
              </label>
            </div>
          )}
        </div>

        <DialogFooter className="flex-shrink-0 pt-2 gap-2 sm:justify-between">
          <Button variant="outline" onClick={onClose} size="sm">
            Cancel
          </Button>
          <div className="flex gap-2">
            {step > 1 ? (
              <Button variant="outline" size="sm" onClick={() => setStep((s) => s - 1)}>
                Back
              </Button>
            ) : null}
            {step < 4 ? (
              <Button
                size="sm"
                className="bg-green-600 hover:bg-green-700"
                disabled={!canAdvanceFromStep(step)}
                onClick={() => setStep((s) => s + 1)}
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

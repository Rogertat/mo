"use client"

import { useMemo, useState } from "react"
import { ChevronDown, ChevronRight } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  readTagScanDraftBlueprint,
  readTagScanDraftMetricCount,
  readTagScanVerificationSummary,
  tagScanCompletenessBadgeVariant,
  tagScanValidationBadgeVariant,
  type TagScanAuditLike,
  type TagScanBadgeVariant,
} from "@/lib/tag-scan-results"

export type TagScanSummaryProps = Readonly<{
  audit: TagScanAuditLike
  projectId?: number | null
  onSaveDraftBlueprint?: () => void | Promise<void>
  savingDraftBlueprint?: boolean
  draftBlueprintMessage?: string | null
}>

function StatusBadge({
  label,
  variant,
}: Readonly<{
  label: string
  variant: TagScanBadgeVariant
}>) {
  return (
    <Badge variant={variant} size="sm" className="font-medium">
      {label}
    </Badge>
  )
}

export function TagScanSummary({
  audit,
  projectId,
  onSaveDraftBlueprint,
  savingDraftBlueprint = false,
  draftBlueprintMessage = null,
}: TagScanSummaryProps) {
  const [limitationsOpen, setLimitationsOpen] = useState(false)
  const verification = useMemo(() => readTagScanVerificationSummary(audit), [audit])
  const draftBlueprint = useMemo(() => readTagScanDraftBlueprint(audit), [audit])
  const draftMetricCount = useMemo(() => readTagScanDraftMetricCount(audit), [audit])
  const hasSkippedItems = verification.skippedItems.length > 0
  const showLimitations = hasSkippedItems || verification.statLines.length > 0

  return (
    <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-2">
          <p className="font-semibold">Tag Scan — configuration assessment</p>
          <p className="text-amber-900/90">{verification.disclaimer}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge
            label={`Completeness: ${verification.completenessLabel}`}
            variant={tagScanCompletenessBadgeVariant(verification.completenessStatus)}
          />
          <StatusBadge
            label={`Validation: ${verification.validationLabel}`}
            variant={tagScanValidationBadgeVariant(verification.validationStatus)}
          />
          {verification.exactValidationRun ? (
            <StatusBadge
              label={
                verification.exactValidationPass
                  ? "Container validation passed"
                  : "Container validation issues"
              }
              variant={verification.exactValidationPass ? "completed" : "pending"}
            />
          ) : null}
        </div>
      </div>

      {verification.statLines.length > 0 ? (
        <div className="mt-3 space-y-1 text-xs text-amber-900/90">
          {verification.statLines.map((line) => (
            <p key={line}>{line}</p>
          ))}
        </div>
      ) : null}

      {verification.validationIssueCount != null && verification.validationIssueCount > 0 ? (
        <p className="mt-2 text-xs font-medium text-amber-900">
          Validation flagged {verification.validationIssueCount} configuration issue
          {verification.validationIssueCount === 1 ? "" : "s"} against XDR expectations.
        </p>
      ) : null}

      {draftBlueprint && projectId && onSaveDraftBlueprint ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="border-amber-300 bg-white text-amber-950 hover:bg-amber-100"
            disabled={savingDraftBlueprint}
            onClick={() => {
              Promise.resolve(onSaveDraftBlueprint()).catch(() => {})
            }}
          >
            {(() => {
              if (savingDraftBlueprint) return "Saving draft…"
              const countSuffix = draftMetricCount > 0 ? ` (${draftMetricCount})` : ""
              return `Save draft blueprint${countSuffix}`
            })()}
          </Button>
          <span className="text-xs text-amber-900/80">
            Imports observed container rules into Define Goals for this project.
          </span>
        </div>
      ) : null}

      {draftBlueprintMessage ? (
        <p className="mt-2 text-xs text-amber-900">{draftBlueprintMessage}</p>
      ) : null}

      {showLimitations ? (
        <Collapsible open={limitationsOpen} onOpenChange={setLimitationsOpen} className="mt-3">
          <CollapsibleTrigger className="flex items-center gap-1 text-xs font-medium text-amber-950 hover:text-amber-900">
            {limitationsOpen ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
            Limitations & skipped items
            {hasSkippedItems ? ` (${verification.skippedItems.length})` : ""}
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-2 space-y-2 text-xs text-amber-900/90">
            <p>
              This scan checks deployed container files only. It does not prove tags fired on
              every live page or interaction.
            </p>
            {hasSkippedItems ? (
              <ul className="list-disc space-y-1 pl-4">
                {verification.skippedItems.map((item, index) => {
                  const label = [item.type, item.reason, item.message, item.url]
                    .filter(Boolean)
                    .join(" — ")
                  return <li key={`${item.url || item.type || "skip"}-${index}`}>{label}</li>
                })}
              </ul>
            ) : (
              <p>No skipped container artifacts were reported for this scan.</p>
            )}
          </CollapsibleContent>
        </Collapsible>
      ) : null}
    </div>
  )
}

"use client"

import { useMemo, useState } from "react"
import { ChevronDown, ChevronRight } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  deepScanCompletenessBadgeVariant,
  deepScanValidationBadgeVariant,
  readDeepScanVerificationSummary,
  type DeepScanAuditLike,
  type DeepScanBadgeVariant,
} from "@/lib/deep-scan-results"

export type DeepScanSummaryProps = Readonly<{
  audit: DeepScanAuditLike
  onDownloadPartial?: () => void
  onRetryFailed?: () => void
  retryingFailed?: boolean
}>

function StatusBadge({
  label,
  variant,
}: Readonly<{
  label: string
  variant: DeepScanBadgeVariant
}>) {
  return (
    <Badge variant={variant} size="sm" className="font-medium">
      {label}
    </Badge>
  )
}

export function DeepScanSummary({
  audit,
  onDownloadPartial,
  onRetryFailed,
  retryingFailed = false,
}: DeepScanSummaryProps) {
  const [limitationsOpen, setLimitationsOpen] = useState(false)
  const verification = useMemo(() => readDeepScanVerificationSummary(audit), [audit])
  const hasSkippedItems = verification.skippedItems.length > 0
  const failedPages = Number(verification.coverage?.urls_failed || 0)
  const showRetry = Boolean(onRetryFailed) && Number.isFinite(failedPages) && failedPages > 0
  const showLimitations =
    hasSkippedItems ||
    verification.statLines.length > 0 ||
    Boolean(verification.inventoryCacheLine)

  return (
    <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-950">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-2">
          <p className="font-semibold">Deep Scan — runtime site assessment</p>
          <p className="text-sky-900/90">{verification.disclaimer}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge
            label={`Completeness: ${verification.completenessLabel}`}
            variant={deepScanCompletenessBadgeVariant(verification.completenessStatus)}
          />
          <StatusBadge
            label={`Validation: ${verification.validationLabel}`}
            variant={deepScanValidationBadgeVariant(verification.validationStatus)}
          />
          {verification.exactValidationRun ? (
            <StatusBadge
              label={
                verification.exactValidationPass
                  ? "Runtime validation passed"
                  : "Runtime validation issues"
              }
              variant={verification.exactValidationPass ? "completed" : "pending"}
            />
          ) : null}
        </div>
      </div>

      {verification.isPartial ? (
        <div className="mt-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
          <p className="font-medium">Partial results — full coverage is not claimed.</p>
          <p className="mt-1 text-amber-900/90">
            Some pages, interactions, or journeys were skipped, failed, or excluded for safety.
            You can still review and export what was checked.
          </p>
          <div className="mt-2 flex flex-wrap gap-3">
            {onDownloadPartial ? (
              <button
                type="button"
                className="text-xs font-semibold text-amber-950 underline underline-offset-2 hover:text-amber-800"
                onClick={onDownloadPartial}
              >
                Download partial results
              </button>
            ) : null}
            {showRetry ? (
              <button
                type="button"
                className="text-xs font-semibold text-amber-950 underline underline-offset-2 hover:text-amber-800 disabled:opacity-60"
                onClick={onRetryFailed}
                disabled={retryingFailed}
              >
                {retryingFailed ? "Retrying failed pages…" : "Retry failed pages"}
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      {verification.statLines.length > 0 ? (
        <div className="mt-3 space-y-1 text-xs text-sky-900/90">
          {verification.statLines.map((line) => (
            <p key={line}>{line}</p>
          ))}
        </div>
      ) : null}

      {verification.inventoryCacheLine ? (
        <p className="mt-2 text-xs text-sky-900/90">{verification.inventoryCacheLine}</p>
      ) : null}

      {showLimitations ? (
        <Collapsible open={limitationsOpen} onOpenChange={setLimitationsOpen} className="mt-3">
          <CollapsibleTrigger className="flex items-center gap-1 text-xs font-medium text-sky-950 hover:text-sky-900">
            {limitationsOpen ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
            Why some items were not checked
            {hasSkippedItems ? ` (${verification.skippedItems.length})` : ""}
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-2 space-y-2 text-xs text-sky-900/90">
            <p>
              Recommended labels: Checked, Issue found, Could not check, Not checked for safety,
              Not applicable. Technical reason codes appear below when reported by the ledger.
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
              <p>No explicit skip rows were reported. Coverage chips show aggregate counts.</p>
            )}
          </CollapsibleContent>
        </Collapsible>
      ) : null}
    </div>
  )
}

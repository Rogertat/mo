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
  pageScanCompletenessBadgeVariant,
  pageScanValidationBadgeVariant,
  readPageScanVerificationSummary,
  type PageScanAuditLike,
  type PageScanBadgeVariant,
} from "@/lib/page-scan-results"

export type PageScanSummaryProps = Readonly<{
  audit: PageScanAuditLike
  onDownloadPartial?: () => void
}>

function StatusBadge({
  label,
  variant,
}: Readonly<{
  label: string
  variant: PageScanBadgeVariant
}>) {
  return (
    <Badge variant={variant} size="sm" className="font-medium">
      {label}
    </Badge>
  )
}

function pageStatusLabel(status: string): string {
  switch (status) {
    case "checked":
      return "Checked"
    case "could_not_check":
      return "Could not check"
    default:
      return "Pending"
  }
}

export function PageScanSummary({ audit, onDownloadPartial }: PageScanSummaryProps) {
  const [pagesOpen, setPagesOpen] = useState(true)
  const verification = useMemo(() => readPageScanVerificationSummary(audit), [audit])

  return (
    <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-2">
          <p className="font-semibold">Page Scan — selected pages only</p>
          <p className="text-emerald-900/90">{verification.disclaimer}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge
            label={`Completeness: ${verification.completenessLabel}`}
            variant={pageScanCompletenessBadgeVariant(verification.completenessStatus)}
          />
          <StatusBadge
            label={`Validation: ${verification.validationLabel}`}
            variant={pageScanValidationBadgeVariant(verification.validationStatus)}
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
          <p className="font-medium">Partial results — full selected-page coverage is not claimed.</p>
          <p className="mt-1 text-amber-900/90">
            One or more selected pages could not be checked. Export still includes what succeeded.
          </p>
          {onDownloadPartial ? (
            <button
              type="button"
              className="mt-2 text-xs font-semibold text-amber-950 underline underline-offset-2 hover:text-amber-800"
              onClick={onDownloadPartial}
            >
              Download partial results
            </button>
          ) : null}
        </div>
      ) : null}

      <p className="mt-3 text-xs text-emerald-900/90">{verification.scopeLine}</p>
      {verification.journeyLine ? (
        <p className="mt-1 text-xs text-emerald-900/90">{verification.journeyLine}</p>
      ) : null}

      {verification.pageRows.length > 0 ? (
        <Collapsible open={pagesOpen} onOpenChange={setPagesOpen} className="mt-3">
          <CollapsibleTrigger className="flex items-center gap-1 text-xs font-medium text-emerald-950 hover:text-emerald-900">
            {pagesOpen ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
            Per-page coverage ({verification.pageRows.length})
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-2 space-y-1 text-xs text-emerald-900/90">
            <ul className="list-disc space-y-1 pl-4">
              {verification.pageRows.map((row) => (
                <li key={row.url}>
                  <span className="font-medium">{pageStatusLabel(row.status)}</span>
                  {" — "}
                  {row.url}
                  {row.scenarioCount != null ? ` (${row.scenarioCount} checks)` : ""}
                </li>
              ))}
            </ul>
          </CollapsibleContent>
        </Collapsible>
      ) : null}
    </div>
  )
}

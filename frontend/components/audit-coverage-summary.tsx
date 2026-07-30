"use client"

import type { AnalyticsPresenceAudit } from "@/lib/audit-api"
import {
  coverageCompletionLabel,
  coverageStatusChips,
  getAuditCoverageSummary,
} from "@/lib/audit-coverage"

export function AuditCoverageSummary({ audit }: { audit: AnalyticsPresenceAudit | null | undefined }) {
  const summary = getAuditCoverageSummary(audit)
  if (!summary) return null

  return (
    <div className="mb-4 rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-gray-900">Coverage summary</p>
          <p className="text-xs text-gray-600">{coverageCompletionLabel(summary.completeness_status)}</p>
        </div>
        <div className="text-xs text-gray-500">
          Validation: {String(summary.validation_status || "not_run")}
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {coverageStatusChips(summary).map((chip) => (
          <div key={chip.label} className="rounded-md border border-gray-100 bg-gray-50 px-3 py-2">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">{chip.label}</p>
            <p className="mt-1 text-sm font-medium text-gray-900">{chip.value}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

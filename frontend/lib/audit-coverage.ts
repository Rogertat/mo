import type { AnalyticsPresenceAudit } from "@/lib/audit-api"

export type CoverageSummary = {
  scan_type?: string
  completeness_status?: string
  urls_declared?: number
  urls_checked?: number
  urls_completed?: number
  urls_failed?: number
  urls_skipped?: number
  interactions_discovered?: number
  interactions_eligible?: number
  interactions_attempted?: number
  interactions_observed?: number
  interactions_terminal?: number
  interactions_skipped?: number
  interaction_failures?: number
  journeys_total?: number
  journeys_terminal?: number
  journeys_completed?: number
  validation_status?: string
  exact_validation_run?: boolean
  exact_validation_pass?: boolean | null
}

export function getAuditCoverageSummary(audit: Partial<AnalyticsPresenceAudit> | null | undefined): CoverageSummary | null {
  const summary = (audit?.evidence_summary as any)?.coverage_summary ?? (audit?.technical_details as any)?.coverage_summary
  return summary && typeof summary === "object" ? (summary as CoverageSummary) : null
}

export function coverageCompletionLabel(status?: string): string {
  switch (String(status || "").toLowerCase()) {
    case "complete":
      return "Scan complete"
    case "failed":
      return "Scan could not be completed"
    default:
      return "Scan completed with gaps"
  }
}

export function coverageStatusChips(summary: CoverageSummary) {
  const checkedPages = summary.urls_checked ?? summary.urls_completed ?? 0
  const declaredPages = summary.urls_declared ?? checkedPages
  const journeysDone = summary.journeys_completed ?? summary.journeys_terminal ?? 0
  return [
    { label: "Checked", value: `${checkedPages}/${declaredPages} pages` },
    { label: "Issue found", value: `${summary.interaction_failures ?? 0} interactions` },
    { label: "Could not check", value: `${summary.urls_failed ?? 0} pages` },
    { label: "Not checked for safety", value: `${summary.interactions_skipped ?? 0} interactions` },
    {
      label: "Not applicable",
      value: `${Math.max(0, (summary.journeys_total ?? 0) - journeysDone)} journeys`,
    },
  ]
}

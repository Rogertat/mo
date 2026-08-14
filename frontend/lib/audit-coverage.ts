import type { AnalyticsPresenceAudit } from "@/lib/audit-api"

export type CoverageSummary = {
  scan_type?: string
  completeness_status?: string
  urls_declared?: number
  urls_checked?: number
  urls_completed?: number
  urls_failed?: number
  urls_skipped?: number
  interactions_checked?: number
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

export type CoverageReasonGroup = {
  label: string
  count: number
}

export function getAuditCoverageSummary(audit: Partial<AnalyticsPresenceAudit> | null | undefined): CoverageSummary | null {
  const summary = (audit?.evidence_summary as any)?.coverage_summary ?? (audit?.technical_details as any)?.coverage_summary
  if (!summary || typeof summary !== "object") return null
  const typed = summary as CoverageSummary
  return {
    ...typed,
    urls_completed: typed.urls_completed ?? typed.urls_checked ?? 0,
    interactions_terminal: typed.interactions_terminal ?? typed.interactions_checked ?? 0,
  }
}

export function coverageCompletionLabel(status?: string): string {
  switch (String(status ?? "").toLowerCase()) {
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

export function coverageReasonGroups(audit: Partial<AnalyticsPresenceAudit> | null | undefined): CoverageReasonGroup[] {
  const summary = getAuditCoverageSummary(audit)
  if (!summary) return []

  const groups: CoverageReasonGroup[] = []
  const failedUrlDetails = ((audit as any)?.technical_details?.failed_url_details ?? []) as Array<{ error?: string }>
  if (Array.isArray(failedUrlDetails) && failedUrlDetails.length > 0) {
    const counts = new Map<string, number>()
    for (const item of failedUrlDetails) {
      const label = String(item?.error ?? "Page check failed").trim() ?? "Page check failed"
      counts.set(label, (counts.get(label) ?? 0) + 1)
    }
    groups.push(...Array.from(counts.entries()).map(([label, count]) => ({ label, count })))
  }
  if ((summary.interactions_skipped ?? 0) > 0) {
    groups.push({
      label: "Not checked for safety",
      count: Number(summary.interactions_skipped ?? 0),
    })
  }
  if ((summary.urls_skipped ?? 0) > 0) {
    groups.push({
      label: "Not checked by coverage limits",
      count: Number(summary.urls_skipped ?? 0),
    })
  }
  return groups
}

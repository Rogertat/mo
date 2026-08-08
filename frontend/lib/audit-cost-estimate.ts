import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

const CHECKS_PER_INTERACTION_PER_PAGE = 3
const BASE_SECONDS_PER_PAGE = 25
const SECONDS_PER_SCOPED_CHECK = 8

const DEPTH_PAGE_COUNTS: Record<string, number> = {
  single: 1,
  "10": 10,
  "25": 25,
  "50": 50,
  "100": 100,
  all: 100,
  entire: 100,
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.max(15, Math.round(seconds / 15) * 15)} seconds`
  if (seconds < 3600) {
    const mins = Math.round(seconds / 60)
    return mins === 1 ? "about 1 minute" : `about ${mins} minutes`
  }
  return "more than 1 hour"
}

export function estimateAuditChecks(
  interactionScope: readonly string[],
  depth: string
): number {
  const pages = DEPTH_PAGE_COUNTS[depth] ?? 1
  const interactions = Math.max(interactionScope.length, 1)
  return pages * interactions * CHECKS_PER_INTERACTION_PER_PAGE
}

export function estimateAuditDuration(
  interactionScope: readonly string[],
  depth: string
): string {
  const pages = DEPTH_PAGE_COUNTS[depth] ?? 1
  const interactions = Math.max(interactionScope.length, 1)
  const seconds =
    pages * BASE_SECONDS_PER_PAGE + pages * interactions * SECONDS_PER_SCOPED_CHECK
  return formatDuration(seconds)
}

export function summarizeInteractionScopeLabels(
  interactionScope: readonly string[],
  options: readonly AuditInteractionFilterKeySpec[]
): string {
  if (interactionScope.length === 0) return "All interactions"
  const labelByKey = new Map(options.map((item) => [item.key, item.label]))
  return interactionScope
    .map((key) => labelByKey.get(key) ?? key)
    .join(", ")
}

import { isRunningDbStatus } from "@/lib/audit-project-status"

/** Terminal overall_status values that should open results (not keep loading). */
export const FINISHED_AUDIT_STATUSES = new Set([
  "COMPLETED",
  "PASS",
  "WARN",
  "FAIL",
  "POOR",
  "EXCELLENT",
  "GOOD",
  "FAIR",
  "CRITICAL",
  "FAILED",
  "CANCELLED",
  "CANCELED",
  "UNKNOWN",
  "ORPHAN",
])

/** True when overall_status is a terminal Website Audit Result (incl. FAIL/FAILED/cancelled). */
export function isTerminalAuditOverallStatus(
  status: string | undefined | null
): boolean {
  if (!status) return false
  if (isRunningDbStatus(status)) return false
  return FINISHED_AUDIT_STATUSES.has(String(status).toUpperCase())
}

export type AuditRunState = {
  overall_status?: string | null
  evidence_summary?: Record<string, unknown> | null
  technical_details?: Record<string, unknown> | null
}

function hasLivePartialFlag(value: unknown): boolean {
  return value === true
}

/** True while the backend is still auditing and streaming partial page results. */
export function isAuditLivePartial(audit: AuditRunState | null | undefined): boolean {
  if (!audit) {
    return false
  }
  if (isRunningDbStatus(audit.overall_status)) {
    return true
  }
  if (hasLivePartialFlag(audit.evidence_summary?.live_partial)) {
    return true
  }
  if (hasLivePartialFlag(audit.technical_details?.live_partial)) {
    return true
  }
  return false
}

export function isAuditRunFinished(
  status: string | undefined | null,
  audit?: AuditRunState | null
): boolean {
  if (isAuditLivePartial(audit ?? { overall_status: status })) {
    return false
  }
  return isTerminalAuditOverallStatus(status)
}

export function collectInProgressAuditSessionIds(
  rows: Array<{ latest_status?: string; latest_audit_session_id?: string }>
): string[] {
  const sessionIds = rows
    .filter((row) => row.latest_status === "In Progress" && row.latest_audit_session_id)
    .map((row) => String(row.latest_audit_session_id))
    .filter(Boolean)

  return [...new Set(sessionIds)]
}

// Re-export cancel helpers for callers that already import this module.
export {
  cancelPollDecisionFromStatus,
  isCancelledAuditStatus,
} from "@/lib/audit-cancel-status"

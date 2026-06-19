import { isRunningDbStatus } from "@/lib/audit-project-status"

const FINISHED_AUDIT_STATUSES = new Set([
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
  "UNKNOWN",
])

export function isAuditRunFinished(status: string | undefined | null): boolean {
  if (!status) {
    return false
  }
  if (isRunningDbStatus(status)) {
    return false
  }
  return FINISHED_AUDIT_STATUSES.has(String(status).toUpperCase())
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

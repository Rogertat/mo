/**
 * Cancel terminal helpers for Deep Scan /status polling.
 * Kept separate from audit-project-status to stay Jest-friendly (no import.meta).
 */

const CANCELLED_AUDIT_STATUSES = new Set(["CANCELLED", "CANCELED"])

/** True when /status reports a user/API cancel (any common casing/spelling). */
export function isCancelledAuditStatus(status: string | undefined | null): boolean {
  if (!status) {
    return false
  }
  return CANCELLED_AUDIT_STATUSES.has(String(status).toUpperCase())
}

export type CancelPollDecision =
  | { readonly stopPolling: true; readonly activity: "Audit cancelled" }
  | { readonly stopPolling: false }

/** Pure decision for loading UI when /status returns a cancel terminal. */
export function cancelPollDecisionFromStatus(status: unknown): CancelPollDecision {
  if (isCancelledAuditStatus(typeof status === "string" ? status : null)) {
    return { stopPolling: true, activity: "Audit cancelled" }
  }
  return { stopPolling: false }
}

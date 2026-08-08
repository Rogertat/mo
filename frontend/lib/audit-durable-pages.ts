/**
 * Helpers for durable Deep Scan page ledger / retry UI (#12).
 * Kept free of React so Jest coverage stays simple.
 */

export type DurableFlagSource = {
  /** Nested shapes vary by audit type; only durable_orchestration is read. */
  evidence_summary?: unknown
  technical_details?: unknown
}

function hasDurableOrchestrationFlag(container: unknown): boolean {
  if (!container || typeof container !== "object") {
    return false
  }
  return Reflect.get(container, "durable_orchestration") === true
}

export function isDurableOrchestrationMarked(
  audit: DurableFlagSource | null | undefined
): boolean {
  if (!audit) {
    return false
  }
  return (
    hasDurableOrchestrationFlag(audit.evidence_summary) ||
    hasDurableOrchestrationFlag(audit.technical_details)
  )
}

export function isPageLedgerUnavailableResponse(ledger: {
  status?: string
} | null | undefined): boolean {
  return String(ledger?.status ?? "").toLowerCase() === "unavailable"
}

export function shouldPollAuditPageLedger(options: {
  readonly ledgerUnavailable: boolean
  readonly isCancelled: boolean
}): boolean {
  if (options.isCancelled) {
    return false
  }
  if (options.ledgerUnavailable) {
    return false
  }
  return true
}

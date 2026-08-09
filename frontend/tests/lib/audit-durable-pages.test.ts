import {
  isDurableOrchestrationMarked,
  isPageLedgerUnavailableResponse,
  shouldPollAuditPageLedger,
} from "@/lib/audit-durable-pages"

describe("audit durable pages helpers", () => {
  it("detects durable orchestration markers", () => {
    expect(isDurableOrchestrationMarked(null)).toBe(false)
    expect(
      isDurableOrchestrationMarked({
        evidence_summary: { durable_orchestration: true },
      })
    ).toBe(true)
    expect(
      isDurableOrchestrationMarked({
        technical_details: { durable_orchestration: true },
      })
    ).toBe(true)
    expect(
      isDurableOrchestrationMarked({
        evidence_summary: {},
        technical_details: {},
      })
    ).toBe(false)
    expect(
      isDurableOrchestrationMarked({
        evidence_summary: {
          total_pages_scanned: 3,
          scanning_time: "1s",
        },
        technical_details: {
          audit_type: "deep",
        },
      })
    ).toBe(false)
    expect(isDurableOrchestrationMarked(undefined)).toBe(false)
    expect(isDurableOrchestrationMarked({ evidence_summary: null })).toBe(false)
    expect(
      isDurableOrchestrationMarked({
        evidence_summary: "not-an-object",
        technical_details: 42,
      })
    ).toBe(false)
  })

  it("detects unavailable page ledger responses", () => {
    expect(isPageLedgerUnavailableResponse({ status: "unavailable" })).toBe(true)
    expect(isPageLedgerUnavailableResponse({ status: "ok" })).toBe(false)
    expect(isPageLedgerUnavailableResponse(null)).toBe(false)
  })

  it("stops page-ledger polling when unavailable or cancelled", () => {
    expect(
      shouldPollAuditPageLedger({ ledgerUnavailable: false, isCancelled: false })
    ).toBe(true)
    expect(
      shouldPollAuditPageLedger({ ledgerUnavailable: true, isCancelled: false })
    ).toBe(false)
    expect(
      shouldPollAuditPageLedger({ ledgerUnavailable: false, isCancelled: true })
    ).toBe(false)
  })
})

import {
  cancelPollDecisionFromStatus,
  isCancelledAuditStatus,
} from "@/lib/audit-cancel-status"

describe("audit cancel status helpers", () => {
  it("detects cancelled poll statuses from /status", () => {
    expect(isCancelledAuditStatus("CANCELLED")).toBe(true)
    expect(isCancelledAuditStatus("canceled")).toBe(true)
    expect(isCancelledAuditStatus("COMPLETED")).toBe(false)
    expect(isCancelledAuditStatus(null)).toBe(false)
  })

  it("returns stop-polling decision for cancel terminals", () => {
    expect(cancelPollDecisionFromStatus("CANCELLED")).toEqual({
      stopPolling: true,
      activity: "Audit cancelled",
    })
    expect(cancelPollDecisionFromStatus("RUNNING")).toEqual({ stopPolling: false })
    expect(cancelPollDecisionFromStatus(42)).toEqual({ stopPolling: false })
  })
})

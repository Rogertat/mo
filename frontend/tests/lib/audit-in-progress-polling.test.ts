import {
  collectInProgressAuditSessionIds,
  isAuditLivePartial,
  isAuditRunFinished,
} from "@/lib/audit-in-progress-polling"

describe("audit in-progress polling helpers", () => {
  it("collects unique in-progress session ids", () => {
    const ids = collectInProgressAuditSessionIds([
      { latest_status: "In Progress", latest_audit_session_id: "sess-1" },
      { latest_status: "In Progress", latest_audit_session_id: "sess-1" },
      { latest_status: "Completed", latest_audit_session_id: "sess-2" },
    ])

    expect(ids).toEqual(["sess-1"])
  })

  it("detects finished audit statuses without treating running as finished", () => {
    expect(isAuditRunFinished("RUNNING")).toBe(false)
    expect(isAuditRunFinished("IN_PROGRESS")).toBe(false)
    expect(isAuditRunFinished("PASS")).toBe(true)
    expect(isAuditRunFinished("FAILED")).toBe(true)
    expect(isAuditRunFinished("CANCELLED")).toBe(true)
    expect(isAuditRunFinished("FAIL")).toBe(true)
  })

  it("treats live partial audits as still running even when status is FAIL", () => {
    const liveAudit = {
      overall_status: "FAIL",
      evidence_summary: { live_partial: true },
      technical_details: { live_partial: true },
    }
    expect(isAuditLivePartial(liveAudit)).toBe(true)
    expect(isAuditRunFinished("FAIL", liveAudit)).toBe(false)
  })
})

import { describe, expect, it } from "vitest"
import {
  collectInProgressAuditSessionIds,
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
  })
})

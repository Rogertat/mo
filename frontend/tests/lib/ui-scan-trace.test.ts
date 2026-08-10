import {
  logUiResultsError,
  logUiResultsLoaded,
  logUiScanAccepted,
  logUiScanStarted,
  logUiScheduleCrud,
  summarizeRowStatuses,
} from "@/lib/ui-scan-trace"
import { isTerminalAuditOverallStatus } from "@/lib/audit-in-progress-polling"
import { isTerminalDashboardStatus } from "@/lib/audit-project-status"

describe("ui-scan-trace", () => {
  const infoSpy = jest.spyOn(console, "info").mockImplementation(() => {})

  afterEach(() => {
    infoSpy.mockClear()
  })

  afterAll(() => {
    infoSpy.mockRestore()
  })

  it("emits ui_scan_started and ui_scan_accepted without secrets", () => {
    logUiScanStarted({
      project_id: 3,
      platforms: ["gtm", "launch"],
      scan_type: "page_scan",
    })
    logUiScanAccepted({
      project_id: 3,
      audit_session_id: "audit_abc",
      audit_group_id: "group_1",
      result_id: 99,
    })

    expect(infoSpy).toHaveBeenCalledWith(
      "ui_scan_started",
      expect.objectContaining({
        project_id: 3,
        platforms: ["gtm", "launch"],
        scan_type: "page_scan",
        execution_source: "UI",
      })
    )
    expect(infoSpy).toHaveBeenCalledWith(
      "ui_scan_accepted",
      expect.objectContaining({
        audit_session_id: "audit_abc",
        audit_group_id: "group_1",
        result_id: 99,
      })
    )
  })

  it("emits ui_schedule_crud and results load/error events", () => {
    logUiScheduleCrud({
      operation: "create",
      schedule_id: 12,
      project_id: 4,
      status: "active",
    })
    logUiResultsLoaded({
      project_id: 4,
      count: 2,
      status_summary: "Completed:1,Failed:1",
      scan_id: "sess-1",
    })
    logUiResultsError({ error: "timeout", project_id: 4, scan_id: "sess-1" })

    expect(infoSpy).toHaveBeenCalledWith(
      "ui_schedule_crud",
      expect.objectContaining({ operation: "create", schedule_id: 12 })
    )
    expect(infoSpy).toHaveBeenCalledWith(
      "ui_results_loaded",
      expect.objectContaining({ count: 2, status_summary: "Completed:1,Failed:1" })
    )
    expect(infoSpy).toHaveBeenCalledWith(
      "ui_results_error",
      expect.objectContaining({ error: "timeout", scan_id: "sess-1" })
    )
  })

  it("summarizes dashboard row statuses", () => {
    expect(
      summarizeRowStatuses([
        { latest_status: "Completed" },
        { latest_status: "Failed" },
        { latest_status: "Completed" },
      ])
    ).toBe("Completed:2,Failed:1")
  })
})

describe("terminal status helpers", () => {
  it("treats FAIL/FAILED/CANCELLED as terminal for deep-links", () => {
    expect(isTerminalAuditOverallStatus("FAIL")).toBe(true)
    expect(isTerminalAuditOverallStatus("FAILED")).toBe(true)
    expect(isTerminalAuditOverallStatus("CANCELLED")).toBe(true)
    expect(isTerminalAuditOverallStatus("RUNNING")).toBe(false)
    expect(isTerminalDashboardStatus("Failed")).toBe(true)
    expect(isTerminalDashboardStatus("Cancelled")).toBe(true)
    expect(isTerminalDashboardStatus("In Progress")).toBe(false)
  })
})

import type { AuditDashboardProject } from "@/lib/audit-api"
import { buildAuditDashboardRows } from "@/lib/audit-dashboard-rows"

jest.mock("@/lib/audit-project-status", () => ({
  enrichProjectFromAudits: (
    latest: { overall_status?: string; audit_session_id?: string; health_score?: number } | null
  ) => {
    const status = String(latest?.overall_status || "").toUpperCase()
    let cleanStatus = "Yet to start"
    if (status === "RUNNING") cleanStatus = "In Progress"
    else if (["PASS", "POOR", "WARN", "FAIL"].includes(status)) cleanStatus = "Completed"
    return {
      cleanStatus,
      healthScore: latest?.health_score,
      auditSessionId: latest?.audit_session_id,
    }
  },
}))

jest.mock("@/lib/audit-multi-platform", () => ({
  backendTypeToFrontend: (type: string) => {
    if (type === "gtm") return "gtm"
    if (type === "aep_websdk") return "aep_websdk"
    return "adobe_launch"
  },
}))

const normalizeAuditType = (value: unknown) => {
  const raw = String(value || "").trim().toLowerCase()
  if (raw === "launch" || raw === "adobe_launch") return "adobe_launch" as const
  if (raw === "gtm") return "gtm" as const
  if (raw === "aep_websdk") return "aep_websdk" as const
  return "" as const
}

describe("buildAuditDashboardRows", () => {
  it("creates a yet-to-start row when a project has no audits", () => {
    const rows = buildAuditDashboardRows(
      [{ id: 7, title: "Demo", created_date: "January 1, 2026", audits: [] }],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_status).toBe("Yet to start")
    expect(rows[0].audit_row_id).toBe("project-7-no-audit")
  })

  it("keeps only the latest audit run per project by default", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 11,
              audit_session_id: "sess-running",
              overall_status: "RUNNING",
              health_score: 0,
              created_date: "2026-06-12T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 10,
              audit_session_id: "sess-done",
              overall_status: "PASS",
              health_score: 88,
              created_date: "2026-06-11T10:00:00Z",
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_status).toBe("In Progress")
    expect(rows[0].latest_audit_type).toBe("adobe_launch")
    expect(rows[0].latest_audit_session_id).toBe("sess-running")
  })

  it("can still emit one row per audit run when latestOnly is false", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 11,
              audit_session_id: "sess-running",
              overall_status: "RUNNING",
              health_score: 0,
              created_date: "2026-06-12T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 10,
              audit_session_id: "sess-done",
              overall_status: "PASS",
              health_score: 88,
              created_date: "2026-06-11T10:00:00Z",
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType,
      {},
      { latestOnly: false }
    )

    expect(rows).toHaveLength(2)
    expect(rows[0].latest_status).toBe("In Progress")
    expect(rows[1].latest_status).toBe("Completed")
    expect(rows[1].latest_health_score).toBe(88)
  })

  it("resolves tag scan type from technical_details.scan_type", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 659,
          title: "Xerabank",
          created_date: "July 30, 2026",
          audits: [
            {
              id: 764,
              audit_session_id: "sess-tag",
              overall_status: "COMPLETED",
              health_score: 100,
              created_date: "2026-07-30T10:00:00Z",
              technical_details: { audit_type: "launch", scan_type: "tag_scan" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_scan_type).toBe("tag_scan")
    expect(rows[0].latest_scan_type_label).toBe("Tag Scan")
  })

  it("defaults legacy runtime audits without scan_type to Page Scan", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 10,
              audit_session_id: "sess-done",
              overall_status: "PASS",
              health_score: 88,
              created_date: "2026-06-11T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows[0].latest_scan_type).toBe("page_scan")
    expect(rows[0].latest_scan_type_label).toBe("Page Scan")
  })

  it("merges audits with the same audit_group_id into one dashboard row", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 42,
          title: "Xerabank",
          created_date: "July 3, 2026",
          audits: [
            {
              id: 101,
              audit_session_id: "sess-launch",
              audit_group_id: "group-abc",
              overall_status: "POOR",
              health_score: 31,
              created_date: "2026-07-03T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 102,
              audit_session_id: "sess-gtm",
              audit_group_id: "group-abc",
              overall_status: "POOR",
              health_score: 43,
              created_date: "2026-07-03T10:00:01Z",
              technical_details: { audit_type: "gtm" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].audit_group_id).toBe("group-abc")
    expect(rows[0].is_multi_platform).toBe(true)
    expect(rows[0].latest_audit_types).toEqual(
      expect.arrayContaining(["adobe_launch", "gtm"])
    )
    expect(rows[0].latest_health_score).toBe(31)
    expect(rows[0].latest_status).toBe("Completed")
    expect(rows[0].audit_row_id).toBe("project-42-group-group-abc")
  })

  it("prefers the newest group over older ungrouped audits", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 42,
          title: "Xerabank",
          created_date: "July 3, 2026",
          audits: [
            {
              id: 90,
              audit_session_id: "sess-old",
              overall_status: "PASS",
              health_score: 90,
              created_date: "2026-06-01T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 101,
              audit_session_id: "sess-launch",
              audit_group_id: "group-new",
              overall_status: "POOR",
              health_score: 31,
              created_date: "2026-07-03T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 102,
              audit_session_id: "sess-gtm",
              audit_group_id: "group-new",
              overall_status: "POOR",
              health_score: 43,
              created_date: "2026-07-03T10:00:01Z",
              technical_details: { audit_type: "gtm" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].audit_group_id).toBe("group-new")
    expect(rows[0].is_multi_platform).toBe(true)
  })
})

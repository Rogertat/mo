import type { AuditDashboardProject } from "@/lib/audit-api"
import { buildAuditDashboardRows } from "@/lib/audit-dashboard-rows"

const normalizeAuditType = (value: unknown) => {
  const raw = String(value || "").trim().toLowerCase()
  if (raw === "launch" || raw === "adobe_launch") return "adobe_launch" as const
  if (raw === "gtm") return "gtm" as const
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

  it("creates one row per audit run with latest status", () => {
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

    expect(rows).toHaveLength(2)
    expect(rows[0].latest_status).toBe("In Progress")
    expect(rows[0].latest_audit_type).toBe("adobe_launch")
    expect(rows[1].latest_status).toBe("Completed")
    expect(rows[1].latest_health_score).toBe(88)
  })
})

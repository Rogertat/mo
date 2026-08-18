import type { AuditDashboardProject } from "@/lib/audit-api"
import {
  buildAuditDashboardRows,
  canDeleteDashboardRow,
  collectDashboardRowAuditIds,
} from "@/lib/audit-dashboard-rows"

jest.mock("@/lib/audit-project-status", () => {
  const getCleanStatus = (dbStatus: string): string => {
    if (!dbStatus) return "Yet to start"
    const status = dbStatus.toUpperCase().replace(/-/g, "_")
    if (status === "COMPLETED") return "Completed"
    if (status === "CANCELLED" || status === "CANCELED") return "Cancelled"
    if (status === "FAILED") return "Failed"
    if (status === "UNKNOWN") return "Completed"
    if (
      ["FAIL", "WARN", "PASS", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"].includes(
        status
      )
    ) {
      return "Completed"
    }
    if (status === "RUNNING" || status === "IN_PROGRESS") {
      return "In Progress"
    }
    return "Yet to start"
  }

  return {
    getCleanStatus,
    enrichProjectFromAudits: (
      latest: { overall_status?: string; audit_session_id?: string; health_score?: number } | null
    ) => {
      let cleanStatus = getCleanStatus(latest?.overall_status ?? "")
      if (cleanStatus === "Yet to start" && latest?.audit_session_id) {
        cleanStatus = "Completed"
      }
      return {
        cleanStatus,
        healthScore: latest?.health_score,
        auditSessionId: latest?.audit_session_id,
      }
    },
  }
})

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

  it("includes terminal FAIL health-score rows as Completed (still visible)", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 12,
              audit_session_id: "sess-fail",
              overall_status: "FAIL",
              health_score: 12,
              created_date: "2026-06-12T10:00:00Z",
              technical_details: { audit_type: "gtm", scan_type: "page_scan" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_status).toBe("Completed")
    expect(rows[0].latest_audit_session_id).toBe("sess-fail")
    expect(rows[0].latest_health_score).toBe(12)
  })

  it("includes technical FAILED rows as Failed (not filtered out)", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 13,
              audit_session_id: "sess-failed",
              overall_status: "FAILED",
              health_score: 0,
              created_date: "2026-06-12T11:00:00Z",
              technical_details: {
                audit_type: "launch",
                scan_type: "deep_scan",
                enqueue_trigger: "manual",
              },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_status).toBe("Failed")
    expect(rows[0].latest_audit_session_id).toBe("sess-failed")
    expect(rows[0].latest_enqueue_trigger).toBe("manual")
    expect(rows[0].latest_execution_source).toBe("UI")
  })

  it("includes cancelled rows and keeps them viewable", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Demo",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 14,
              audit_session_id: "sess-cancelled",
              overall_status: "CANCELLED",
              health_score: 0,
              created_date: "2026-06-12T12:00:00Z",
              technical_details: { audit_type: "aep_websdk" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].latest_status).toBe("Cancelled")
    expect(rows[0].latest_audit_session_id).toBe("sess-cancelled")
  })

  it("surfaces scheduled provenance from technical_details", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 9,
          title: "Scheduled",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 20,
              audit_session_id: "sess-sched",
              overall_status: "PASS",
              health_score: 70,
              created_date: "2026-06-13T10:00:00Z",
              technical_details: {
                audit_type: "gtm",
                scheduled: true,
                schedule_id: 55,
                enqueue_trigger: "scheduled",
                scan_type: "page_scan",
              },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].is_scheduled).toBe(true)
    expect(rows[0].latest_schedule_id).toBe(55)
    expect(rows[0].latest_enqueue_trigger).toBe("scheduled")
    expect(rows[0].latest_execution_source).toBe("scheduler")
  })

  it("marks multi-platform groups Failed when any platform FAILED", () => {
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
              audit_group_id: "group-mix",
              overall_status: "PASS",
              health_score: 80,
              created_date: "2026-07-03T10:00:00Z",
              technical_details: { audit_type: "launch" },
            },
            {
              id: 102,
              audit_session_id: "sess-gtm",
              audit_group_id: "group-mix",
              overall_status: "FAILED",
              health_score: 0,
              created_date: "2026-07-03T10:00:01Z",
              technical_details: { audit_type: "gtm" },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows).toHaveLength(1)
    expect(rows[0].is_multi_platform).toBe(true)
    expect(rows[0].latest_status).toBe("Failed")
    expect(rows[0].latest_audit_types).toEqual(
      expect.arrayContaining(["adobe_launch", "gtm"])
    )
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

  it("attaches website URL and URL count from the latest audit", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 7,
          title: "Xerabank",
          project_domain_url: "https://xerabank.xera/",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 10,
              audit_session_id: "sess-done",
              url: "https://xerabank.xera/",
              overall_status: "PASS",
              health_score: 88,
              created_date: "2026-06-11T10:00:00Z",
              technical_details: {
                audit_type: "launch",
                requested_urls: [
                  "https://xerabank.xera/",
                  "https://xerabank.xera/loans",
                  "https://xerabank.xera/cards",
                ],
                audited_url_count: 3,
              },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows[0].website_url).toBe("https://xerabank.xera/")
    expect(rows[0].url_count).toBe(3)
  })

  it("uses requested URL list length when audited_url_count is missing", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 8,
          title: "Demo",
          project_domain_url: "https://example.com",
          created_date: "January 1, 2026",
          audits: [
            {
              id: 11,
              audit_session_id: "sess-pages",
              url: "https://example.com",
              overall_status: "PASS",
              health_score: 70,
              created_date: "2026-06-11T10:00:00Z",
              technical_details: {
                audit_type: "gtm",
                requested_urls: ["https://example.com/", "https://example.com/about"],
              },
            },
          ],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows[0].url_count).toBe(2)
  })

  it("leaves URL count empty when a project has not been audited", () => {
    const rows = buildAuditDashboardRows(
      [
        {
          id: 9,
          title: "Xerabank",
          project_domain_url: "https://xerabank.xera",
          created_date: "January 1, 2026",
          audits: [],
        },
      ] as unknown as AuditDashboardProject[],
      normalizeAuditType
    )

    expect(rows[0].website_url).toBe("https://xerabank.xera")
    expect(rows[0].url_count).toBeNull()
  })
})

describe("collectDashboardRowAuditIds", () => {
  it("returns a single audit id from audit_id", () => {
    expect(collectDashboardRowAuditIds({ audit_id: 42 })).toEqual([42])
  })

  it("returns grouped audit ids for multi-platform rows", () => {
    expect(
      collectDashboardRowAuditIds({
        audit_id: 101,
        is_multi_platform: true,
        group_audit_session_ids: ["sess-launch", "sess-gtm"],
        audits: [
          { id: 101, audit_session_id: "sess-launch" },
          { id: 102, audit_session_id: "sess-gtm" },
        ],
      })
    ).toEqual([101, 102])
  })

  it("blocks delete for yet-to-start rows", () => {
    expect(canDeleteDashboardRow({ audit_id: 42 }, "Yet to start")).toBe(false)
    expect(canDeleteDashboardRow({ audit_id: 42 }, "Completed")).toBe(true)
    expect(canDeleteDashboardRow({ audit_id: 42 }, "In Progress")).toBe(false)
  })
})

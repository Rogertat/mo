import {
  computeJohariCountsFromUrlGroups,
  defaultAuditResultsRowFilters,
  healableRowsInFilterScope,
} from "@/lib/audit-results-filters"

describe("computeJohariCountsFromUrlGroups", () => {
  const urlGroups = [
    {
      url: "https://luma.enablementadobe.com/",
      allCategories: [
        {
          category: "Tag Presence",
          iterations: [
            {
              scenario_id: "aep_page_view",
              scenario_title: "AEP Page View",
              status: "PASS",
              interaction_filter_key: "page_load",
            },
            {
              scenario_id: "aep_cta_1",
              scenario_title: "AEP Button Click - Shop",
              status: "PASS",
              interaction_filter_key: "button_click",
            },
            {
              scenario_id: "aep_cta_2",
              scenario_title: "AEP Button Click - Learn",
              status: "FAIL",
              interaction_filter_key: "button_click",
            },
          ],
        },
      ],
    },
  ]

  it("counts all scenarios when interaction scope is unrestricted", () => {
    const counts = computeJohariCountsFromUrlGroups(urlGroups, {
      goalMetrics: [],
      auditType: "aep_websdk",
    })
    expect(counts).toEqual({
      total: 3,
      open: 2,
      blind: 0,
      hiddenUnknown: 1,
      orphan: 0,
    })
  })

  it("counts only in-scope rows when click interactions are selected", () => {
    const counts = computeJohariCountsFromUrlGroups(urlGroups, {
      goalMetrics: [],
      auditType: "aep_websdk",
      interactionScope: ["button_click"],
    })
    expect(counts).toEqual({
      total: 2,
      open: 1,
      blind: 0,
      hiddenUnknown: 1,
      orphan: 0,
    })
  })

  it("includes page load rows when page load is part of the diagnosis scope", () => {
    const counts = computeJohariCountsFromUrlGroups(urlGroups, {
      goalMetrics: [],
      auditType: "aep_websdk",
      interactionScope: ["button_click", "page_load"],
      showInfrastructureIssues: true,
    })
    expect(counts.total).toBe(3)
    expect(counts.open).toBe(2)
  })

  it("excludes INFO (Not Present) rows from overview total and results table", () => {
    const groupsWithInfo = [
      {
        url: "https://example.com/",
        allCategories: [
          {
            category: "Interactions",
            iterations: [
              {
                scenario_id: "aep_page_view",
                scenario_title: "Page Load",
                status: "PASS",
                interaction_filter_key: "page_load",
              },
              {
                scenario_id: "aep_whatsapp",
                scenario_title: "Click to WhatsApp",
                status: "INFO",
                interaction_filter_key: "click_whatsapp",
              },
              {
                scenario_id: "aep_cta_dark",
                scenario_title: "Button Click",
                status: "FAIL",
                interaction_filter_key: "button_click",
              },
            ],
          },
        ],
      },
    ]
    const counts = computeJohariCountsFromUrlGroups(groupsWithInfo, {
      goalMetrics: [],
      auditType: "aep_websdk",
    })
    expect(counts).toEqual({
      total: 2,
      open: 1,
      blind: 0,
      hiddenUnknown: 1,
      orphan: 0,
    })
  })
})

describe("healableRowsInFilterScope rollback-ready Accurate rows", () => {
  it("keeps PASS rows selectable when an Adobe heal deploy is still active", () => {
    const url = "https://example.com/"
    const ug = {
      url,
      allCategories: [
        {
          category: "Page Lifecycle",
          iterations: [
            {
              scenario_id: "adobe_page_view",
              scenario_title: "Adobe Analytics Page Load",
              status: "PASS",
              interaction_filter_key: "page_load",
            },
          ],
        },
      ],
    }
    const rowKey = "Page Lifecycle::adobe_page_view::0"
    const storageKey = `${url}::${rowKey}`
    const healRecords = {
      [storageKey]: {
        url,
        rowKey,
        implementationId: "impl-adobe-1",
        rolledBack: false,
        history: [
          {
            action: "healed" as const,
            at: "2026-08-03T10:00:00.000Z",
            implementationId: "impl-adobe-1",
            verificationStatus: "verified" as const,
          },
        ],
      },
    }

    const withoutHeal = healableRowsInFilterScope(
      ug,
      "all",
      defaultAuditResultsRowFilters(),
      {},
      [],
      "adobe_launch",
      true,
      ["page_load"],
      "adobe_launch"
    )
    expect(withoutHeal).toHaveLength(0)

    const withHeal = healableRowsInFilterScope(
      ug,
      "all",
      defaultAuditResultsRowFilters(),
      healRecords,
      [],
      "adobe_launch",
      true,
      ["page_load"],
      "adobe_launch"
    )
    expect(withHeal).toHaveLength(1)
    expect(withHeal[0]?.status).toBe("PASS")
  })

  it("keeps PASS rows selectable after rollback so Auto Heal can return", () => {
    const url = "https://example.com/"
    const ug = {
      url,
      allCategories: [
        {
          category: "Page Lifecycle",
          iterations: [
            {
              scenario_id: "adobe_page_view",
              scenario_title: "Adobe Analytics Page Load",
              status: "PASS",
              interaction_filter_key: "page_load",
            },
          ],
        },
      ],
    }
    const rowKey = "Page Lifecycle::adobe_page_view::0"
    const storageKey = `${url}::${rowKey}`
    const healRecords = {
      [storageKey]: {
        url,
        rowKey,
        rolledBack: true,
        rolledBackAt: "2026-08-03T11:00:00.000Z",
        history: [
          {
            action: "healed" as const,
            at: "2026-08-03T10:00:00.000Z",
            implementationId: "impl-adobe-1",
            verificationStatus: "verified" as const,
          },
          {
            action: "rolled_back" as const,
            at: "2026-08-03T11:00:00.000Z",
            implementationId: "impl-adobe-1",
          },
        ],
      },
    }

    const rows = healableRowsInFilterScope(
      ug,
      "all",
      defaultAuditResultsRowFilters(),
      healRecords,
      [],
      "adobe_launch",
      true,
      ["page_load"],
      "adobe_launch"
    )
    expect(rows).toHaveLength(1)
    expect(rows[0]?.status).toBe("PASS")
  })
})

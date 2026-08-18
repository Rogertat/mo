import {
  dedupeWebsiteMenuScenarios,
  fetchMergedWebsiteMenuLabelUrls,
  mergeWebsiteMenuLabelUrls,
  mergeWebsiteMenuPageResults,
  mergeWebsiteMenuResults,
  resolveMergedDiagnosisDurationSeconds,
  scenarioDedupeKey,
} from "@/lib/merge-website-menu-results"
import type { WebsiteMenuBoxes, WebsiteMenuPageResult, WebsiteMenuUrlScenario } from "@/lib/audit-api"

function scenario(
  partial: Partial<WebsiteMenuUrlScenario> & { id: number }
): WebsiteMenuUrlScenario {
  return {
    scenario_id: `scenario_${partial.id}`,
    interaction_filter_key: "page_load",
    issue_type: "Dark Data",
    status: "FAIL",
    ...partial,
  }
}

describe("merge-website-menu-results", () => {
  it("dedupes by backend scenario id", () => {
    const rows = [
      scenario({ id: 101, scenario_title: "Page load" }),
      scenario({ id: 101, scenario_title: "Page load" }),
      scenario({ id: 202, scenario_title: "CTA click" }),
    ]
    expect(dedupeWebsiteMenuScenarios(rows)).toHaveLength(2)
    expect(scenarioDedupeKey(rows[0])).toBe("id:101")
  })

  it("keeps GTM and Adobe rows with different ids on the same page", () => {
    const gtm = scenario({
      id: 101,
      element_metadata: { analytics_platform: "gtm", source_audit_id: 3081 },
    })
    const launch = scenario({
      id: 501,
      element_metadata: { analytics_platform: "adobe_launch", source_audit_id: 3082 },
    })
    expect(dedupeWebsiteMenuScenarios([gtm, launch])).toHaveLength(2)
  })

  it("merges identical xerabank home URLs from two platform audits", () => {
    const makePage = (auditId: number, count: number): WebsiteMenuPageResult => ({
      url: "https://xerabank.xerago.com/",
      scenarios: Array.from({ length: count }, (_, index) =>
        scenario({
          id: auditId * 1000 + index,
          element_metadata: { source_audit_id: auditId, analytics_platform: auditId === 3081 ? "gtm" : "adobe_launch" },
        })
      ),
      interactions: count,
    })

    const merged = mergeWebsiteMenuPageResults([
      makePage(3081, 188),
      makePage(3082, 188),
    ])

    expect(merged).toHaveLength(1)
    expect(merged[0]?.scenarios).toHaveLength(376)
    expect(merged[0]?.interactions).toBe(376)
  })

  it("uses end-to-end wall clock for merged multi-platform duration", () => {
    const gtmBoxes: WebsiteMenuBoxes = {
      diagnostic_score: 10,
      diagnostic_score_out_of: 100,
      total_pages_scanned: 1,
      total_issues_found: 100,
      overview: 100,
      accurate: 0,
      mistracked: 0,
      dark_data: 100,
      unutilized: 0,
      diagnosis_on: "2026-08-18T14:24:00.377716+00:00",
      diagnosis_started_at: "2026-08-18T14:24:00.377716+00:00",
      diagnosis_finished_at: "2026-08-18T14:26:28.288589+00:00",
      diagnosis_duration_seconds: 148.289,
    }
    const launchBoxes: WebsiteMenuBoxes = {
      diagnostic_score: 10,
      diagnostic_score_out_of: 100,
      total_pages_scanned: 1,
      total_issues_found: 100,
      overview: 100,
      accurate: 0,
      mistracked: 0,
      dark_data: 100,
      unutilized: 0,
      diagnosis_on: "2026-08-18T14:26:28.526647+00:00",
      diagnosis_started_at: "2026-08-18T14:26:28.526647+00:00",
      diagnosis_finished_at: "2026-08-18T14:28:56.111133+00:00",
      diagnosis_duration_seconds: 148,
    }

    expect(resolveMergedDiagnosisDurationSeconds(gtmBoxes, launchBoxes)).toBe(296)

    const merged = mergeWebsiteMenuResults([
      {
        menu: {
          audit_id: 3081,
          boxes: gtmBoxes,
          labels: [],
        },
        source: { platform: "gtm", auditId: 3081, label: "Google Tag Manager" },
      },
      {
        menu: {
          audit_id: 3082,
          boxes: launchBoxes,
          labels: [],
        },
        source: { platform: "adobe_launch", auditId: 3082, label: "Adobe Launch" },
      },
    ])

    expect(merged.boxes.diagnosis_duration_seconds).toBe(296)
  })

  it("mergeWebsiteMenuLabelUrls returns one home page for xerabank multi-platform", () => {
    const makeLabelUrls = (auditId: number, platform: "gtm" | "adobe_launch", count: number) => ({
      audit_id: auditId,
      audit_url: "https://xerabank.xerago.com/",
      home_host: "xerabank.xerago.com",
      key: "home",
      label: "Home",
      urls: 1,
      interactions: count,
      accurate: 0,
      mistracked: 0,
      dark_data: count,
      unutilized: 0,
      page_results: [
        {
          url: "https://xerabank.xerago.com/",
          scenarios: Array.from({ length: count }, (_, index) =>
            scenario({ id: auditId * 1000 + index })
          ),
          interactions: count,
        },
      ],
    })

    const merged = mergeWebsiteMenuLabelUrls([
      {
        data: makeLabelUrls(3081, "gtm", 188),
        source: { platform: "gtm", auditId: 3081, label: "Google Tag Manager" },
      },
      {
        data: makeLabelUrls(3082, "adobe_launch", 188),
        source: { platform: "adobe_launch", auditId: 3082, label: "Adobe Launch" },
      },
    ])

    expect(merged.page_results).toHaveLength(1)
    expect(merged.page_results[0]?.scenarios).toHaveLength(376)
  })

  it("fetchMergedWebsiteMenuLabelUrls skips platforms missing the label", async () => {
    const homeData = {
      audit_id: 3081,
      audit_url: "https://xerabank.xerago.com/",
      home_host: "xerabank.xerago.com",
      key: "home",
      label: "Home",
      urls: 1,
      interactions: 2,
      accurate: 0,
      mistracked: 0,
      dark_data: 2,
      unutilized: 0,
      page_results: [
        {
          url: "https://xerabank.xerago.com/",
          scenarios: [scenario({ id: 101 }), scenario({ id: 102 })],
          interactions: 2,
        },
      ],
    }

    const merged = await fetchMergedWebsiteMenuLabelUrls(
      [
        { platform: "gtm", auditId: 3081, label: "Google Tag Manager" },
        { platform: "adobe_launch", auditId: 3082, label: "Adobe Launch" },
      ],
      "Home",
      async (auditId) => {
        if (auditId === 3082) {
          throw new Error("No website-menu label matched 'Home' for audit 3082")
        }
        return homeData
      }
    )

    expect(merged.page_results).toHaveLength(1)
    expect(merged.page_results[0]?.scenarios).toHaveLength(2)
    expect(merged.subtitle).toContain("1 platform(s) have no data for this label yet.")
  })

  it("fetchMergedWebsiteMenuLabelUrls throws when every platform lacks the label", async () => {
    await expect(
      fetchMergedWebsiteMenuLabelUrls(
        [{ platform: "gtm", auditId: 3096, label: "Google Tag Manager" }],
        "Home",
        async () => {
          throw new Error("No website-menu label matched 'Home' for audit 3096")
        }
      )
    ).rejects.toThrow(/no website-menu label matched 'Home'/i)
  })
})

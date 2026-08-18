import { describe, expect, it } from "vitest"
import {
  dedupeWebsiteMenuScenarios,
  mergeWebsiteMenuLabelUrls,
  mergeWebsiteMenuPageResults,
  scenarioDedupeKey,
} from "@/lib/merge-website-menu-results"
import type { WebsiteMenuPageResult, WebsiteMenuUrlScenario } from "@/lib/audit-api"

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
})

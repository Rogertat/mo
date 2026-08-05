import {
  collectAllowedHealMetricIds,
  collectIssueTypesFromHealContext,
  findMatchingGoalMetricForHeal,
  healRowMatchesMetricSpec,
  healSelectionRequiresDataLayerContract,
  healSelectionRequiresSiteDataLayerPush,
  scenarioToIssueTypes,
} from "../../lib/audit-heal-scenario-registry"
import { setHealInteractionMappings } from "../../lib/heal-interaction-config"
import { defaultHealInteractionMappingsForTests } from "../fixtures/heal-interaction-config.fixture"
import type { GoalMetricSpec } from "../../lib/audit-interaction-utils"

beforeAll(() => {
  setHealInteractionMappings(defaultHealInteractionMappingsForTests())
})

describe("audit-heal-scenario-registry", () => {
  it("maps structured scenario ids to issue types", () => {
    expect(scenarioToIssueTypes("adobe_analytics_beacons")).toEqual(["Tag presence"])
    expect(scenarioToIssueTypes("form_tracking_1_formstart")).toEqual(["Form"])
  })

  it("merges explicit and scenario-derived issue types", () => {
    expect(
      collectIssueTypesFromHealContext(["Button / CTA"], ["adobe_analytics_beacons"])
    ).toEqual(expect.arrayContaining(["Button / CTA", "Tag presence"]))
  })

  it("does not require data layer for launch infrastructure scenarios", () => {
    expect(
      healSelectionRequiresDataLayerContract(
        [{ scenario_id: "adobe_analytics_beacons", category: "Tag Presence Audit" }],
        ["adobe_analytics_beacons"]
      )
    ).toBe(false)
  })

  it("requires data layer for form tracking scenarios", () => {
    expect(
      healSelectionRequiresDataLayerContract(
        [{ scenario_id: "form_tracking_1_formstart" }],
        ["form_tracking_1_formstart"]
      )
    ).toBe(true)
    expect(
      healSelectionRequiresSiteDataLayerPush(
        [{ scenario_id: "form_tracking_1_formstart" }],
        ["form_tracking_1_formstart"]
      )
    ).toBe(true)
  })

  it("requires Define Goals metrics but not site datalayer push for error page scenarios", () => {
    expect(
      healSelectionRequiresDataLayerContract(
        [{ scenario_id: "page404_error_tagging", category: "Error Detection" }],
        ["page404_error_tagging"]
      )
    ).toBe(true)
    expect(
      healSelectionRequiresSiteDataLayerPush(
        [{ scenario_id: "page404_error_tagging", category: "Error Detection" }],
        ["page404_error_tagging"]
      )
    ).toBe(false)
  })

  it("matches error page heal rows to pageload metrics by trigger type (not metric name)", () => {
    const pageloadMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Site health",
      kpiName: "404 KPI",
      metricId: 99,
      metricName: "Any Instance Pageload Metric",
      eventName: "errorPageView",
      dimensions: [{ name: "Requested URL", datalayerPaths: ["page.requestedUrl"] }],
      eventPaths: ["page.pageType"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = { scenario_id: "page404_error_tagging", category: "Error Detection" }
    expect(healRowMatchesMetricSpec(pageloadMetric, row)).toBe(true)
    expect(findMatchingGoalMetricForHeal([pageloadMetric], row)?.metricId).toBe(99)
  })

  it("matches form start rows to focus-trigger metrics", () => {
    const formStartMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Form",
      kpiName: "Form KPI",
      metricId: 1,
      metricName: "Form Start",
      eventName: "formStart",
      dimensions: [{ name: "Form name", datalayerPaths: ["form.name"] }],
      eventPaths: ["form.name"],
      triggerTypes: new Set(["focus"]),
    }

    expect(
      healRowMatchesMetricSpec(formStartMetric, {
        scenario_id: "form_tracking_1_formStart",
        category: "Form & Engagement Tracking Audit",
      })
    ).toBe(true)
  })

  it("matches click-to-phone rows to internalCampaign metrics", () => {
    const ctaMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Traffic and Engagement",
      kpiName: "Click-Through Rate (CTR)",
      metricId: 27,
      metricName: "Internal Campaign Click",
      eventName: "internalcampaignClick",
      dimensions: [
        { name: "Internal Campaign CTA Text", datalayerPaths: ["internalCampaign.ctatext"] },
      ],
      eventPaths: [],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = {
      scenario_id: "click_to_phone_tracking",
      category: "Tag Presence Audit",
    }
    expect(scenarioToIssueTypes("click_to_phone_tracking")).toEqual(["Button / CTA"])
    expect(healRowMatchesMetricSpec(ctaMetric, row)).toBe(true)
    expect(findMatchingGoalMetricForHeal([ctaMetric], row)?.metricId).toBe(27)
  })

  it("matches button/CTA rows to internalCampaign metrics with pageload triggers", () => {
    const ctaMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Traffic and Engagement",
      kpiName: "Click-Through Rate (CTR)",
      metricId: 27,
      metricName: "Internal Campaign Click",
      eventName: "internalcampaignClick",
      dimensions: [
        { name: "Internal Campaign CTA Text", datalayerPaths: ["internalCampaign.ctatext"] },
      ],
      eventPaths: [],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = {
      scenario_id: "button_tracking_summary",
      category: "Button Click Tracking",
    }
    expect(healRowMatchesMetricSpec(ctaMetric, row)).toBe(true)
    expect(findMatchingGoalMetricForHeal([ctaMetric], row)?.metricId).toBe(27)
    expect(scenarioToIssueTypes("button_tracking_summary")).toEqual(["Button / CTA"])
  })

  it("does not match button/CTA rows to internal search metrics", () => {
    const searchMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Traffic and Engagement",
      kpiName: "Internal Search",
      metricId: 33,
      metricName: "Search Result Click",
      eventName: "searchresultClick",
      dimensions: [{ name: "Search Keyword", datalayerPaths: ["searches.withResult"] }],
      eventPaths: [],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    expect(
      healRowMatchesMetricSpec(searchMetric, {
        scenario_id: "button_tracking_summary",
        category: "Button Click Tracking",
      })
    ).toBe(false)
  })

  it("matches infrastructure RSID rows to any pageload metric including Click metrics", () => {
    const ctaPageloadMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Traffic and Engagement",
      kpiName: "Click-Through Rate (CTR)",
      metricId: 27,
      metricName: "Internal Campaign Click",
      eventName: "internalcampaignClick",
      dimensions: [
        { name: "Internal Campaign CTA Text", datalayerPaths: ["internalCampaign.ctatext"] },
      ],
      eventPaths: [],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = { scenario_id: "rsid_detection", category: "Library validation" }
    expect(healRowMatchesMetricSpec(ctaPageloadMetric, row)).toBe(true)
    expect(findMatchingGoalMetricForHeal([ctaPageloadMetric], row)?.metricId).toBe(27)
  })

  it("does not match error page rows to Click internalCampaign pageload metrics", () => {
    const ctaPageloadMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Traffic and Engagement",
      kpiName: "Click-Through Rate (CTR)",
      metricId: 27,
      metricName: "Internal Campaign Click",
      eventName: "internalcampaignClick",
      dimensions: [
        { name: "Internal Campaign CTA Text", datalayerPaths: ["internalCampaign.ctatext"] },
      ],
      eventPaths: [],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = { scenario_id: "page404_error_tagging", category: "Error Detection" }
    expect(healRowMatchesMetricSpec(ctaPageloadMetric, row)).toBe(false)
    expect(findMatchingGoalMetricForHeal([ctaPageloadMetric], row)).toBeNull()
  })

  it("maps search and hover scenario ids to issue types", () => {
    expect(scenarioToIssueTypes("internal_search_tracking")).toEqual(["Internal search"])
    expect(scenarioToIssueTypes("gtm_hover_tracking")).toEqual(["Hover"])
  })

  it("selects one pageload metric for infrastructure beacon heal rows", () => {
    const formLoadMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Conversion",
      kpiName: "Conversion Rate",
      metricId: 1,
      metricName: "Form Load",
      eventName: "formLoad",
      dimensions: [{ name: "Form Name", datalayerPaths: ["form.name"] }],
      eventPaths: ["form.name"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }
    const formCompleteMetric: GoalMetricSpec = {
      ...formLoadMetric,
      metricId: 2,
      metricName: "Form Complete",
      eventName: "formComplete",
    }
    const pageMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Site health",
      kpiName: "Page KPI",
      metricId: 99,
      metricName: "Page View",
      eventName: "pageLoad",
      dimensions: [{ name: "Page Type", datalayerPaths: ["page.pageType"] }],
      eventPaths: ["page.pageType"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const row = { scenario_id: "adobe_analytics_beacons", category: "Tag Presence Audit" }
    const allowed = collectAllowedHealMetricIds(
      [formLoadMetric, formCompleteMetric, pageMetric],
      [row]
    )
    expect(allowed.size).toBe(1)
    expect(allowed.has(99)).toBe(true)
    expect(findMatchingGoalMetricForHeal([formLoadMetric, pageMetric], row)?.metricId).toBe(99)
  })

  it("selects one pageload metric when only form pageload metrics exist", () => {
    const formLoadMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Conversion",
      kpiName: "Conversion Rate",
      metricId: 1,
      metricName: "Form Load",
      eventName: "formLoad",
      dimensions: [{ name: "Form Name", datalayerPaths: ["form.name"] }],
      eventPaths: ["form.name"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }
    const formCompleteMetric: GoalMetricSpec = {
      ...formLoadMetric,
      metricId: 2,
      metricName: "Form Complete",
      eventName: "formComplete",
    }

    const row = { scenario_id: "adobe_analytics_beacons", category: "Tag Presence Audit" }
    const allowed = collectAllowedHealMetricIds([formLoadMetric, formCompleteMetric], [row])
    expect(allowed.size).toBe(1)
    expect(allowed.has(1)).toBe(true)
  })

  it("matches GTM login auth metrics to login_tracking heal rows", () => {
    const loginMetric: GoalMetricSpec = {
      goalName: "Authentication",
      kpiCategoryName: "Authentication",
      kpiName: "Login",
      metricId: 41,
      metricName: "Login",
      eventName: "login",
      dimensions: [
        { name: "Form ID", datalayerPaths: ["form_id"] },
        { name: "Form Name", datalayerPaths: ["form_name"] },
      ],
      eventPaths: ["form_id", "form_name"],
      hasPageloadTrigger: false,
      triggerTypes: new Set(["click"]),
    }
    const row = {
      scenario_id: "login_tracking",
      interaction_filter_key: "login",
      category: "Authentication Interactions",
    }
    expect(findMatchingGoalMetricForHeal([loginMetric], row)?.metricId).toBe(41)
  })

  it("matches Launch clickInteraction auth metrics to login_tracking heal rows", () => {
    const launchLoginMetric: GoalMetricSpec = {
      goalName: "Authentication",
      kpiCategoryName: "Authentication",
      kpiName: "Login",
      metricId: 42,
      metricName: "Login",
      eventName: "clickInteraction",
      dimensions: [
        { name: "CTA Text", datalayerPaths: ["clickInteraction.label"] },
        { name: "Category", datalayerPaths: ["clickInteraction.category"] },
      ],
      eventPaths: ["clickInteraction.label", "clickInteraction.category"],
      hasPageloadTrigger: false,
      triggerTypes: new Set(["click"]),
    }
    const row = {
      scenario_id: "login_tracking",
      interaction_filter_key: "login",
      category: "Authentication Interactions",
    }
    expect(findMatchingGoalMetricForHeal([launchLoginMetric], row)?.metricId).toBe(42)
  })
})

import {
  validateAdobeHealPrerequisites,
  type AdobeHealValidationRow,
} from "../../lib/audit-adobe-heal-validation"
import type { GoalMetricSpec } from "../../lib/audit-interaction-utils"
import { setHealInteractionMappings } from "../../lib/heal-interaction-config"
import { defaultHealInteractionMappingsForTests } from "../fixtures/heal-interaction-config.fixture"

const baseMetric: GoalMetricSpec = {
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

describe("audit-adobe-heal-validation", () => {
  beforeEach(() => {
    setHealInteractionMappings(defaultHealInteractionMappingsForTests())
  })

  const urlGroups = [
    {
      url: "https://example.com/contact",
      allCategories: [
        {
          iterations: [
            {
              scenario_id: "adobe_launch",
              status: "FAIL",
              details: "Launch script not detected",
            },
          ],
        },
      ],
    },
  ]

  it("flags missing Launch script on audited URL", () => {
    const rows: AdobeHealValidationRow[] = [
      { scenario_id: "form_tracking_1_formStart", category: "Form & Engagement Tracking Audit", status: "FAIL" },
    ]
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows,
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups,
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const launch = result.checks.find((c) => c.id === "launch_script_missing")
    expect(launch?.passed).toBe(false)
    expect(result.hasBlockers).toBe(true)
  })

  it("labels script presence for GTM and AEP platforms", () => {
    const rows: AdobeHealValidationRow[] = [
      { scenario_id: "gtm_cta_tracking", status: "FAIL" },
    ]
    const gtm = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/",
      rows,
      scenarioIds: ["gtm_cta_tracking"],
      urlGroups: [
        {
          url: "https://example.com/",
          allCategories: [{ iterations: [{ scenario_id: "gtm_tag_presence", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
      deployPlatform: "gtm",
    })
    expect(gtm.checks.find((c) => c.id === "launch_script_missing")?.label).toMatch(/Google Tag Manager/i)
    expect(gtm.checks.find((c) => c.id === "launch_script_missing")?.passed).toBe(true)

    const aep = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/",
      rows: [{ scenario_id: "aep_button_click_tracking", status: "FAIL" }],
      scenarioIds: ["aep_button_click_tracking"],
      urlGroups: [
        {
          url: "https://example.com/",
          allCategories: [{ iterations: [{ scenario_id: "aep_websdk_loaded", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
      deployPlatform: "aep_websdk",
    })
    expect(aep.checks.find((c) => c.id === "launch_script_missing")?.label).toMatch(/Web SDK/i)
    expect(aep.checks.find((c) => c.id === "launch_script_missing")?.passed).toBe(true)
  })

  it("flags missing data layer paths in Define Goals for interaction heals", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [{ scenario_id: "form_tracking_1_formStart", status: "FAIL" }],
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          ...baseMetric,
          eventName: "",
          eventPaths: [],
          dimensions: [],
        },
      ],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(false)
    expect(dataLayer?.message).toContain("datalayer_event_name")
  })

  it("passes data layer check for Launch infrastructure scenarios when goals are saved", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [{ scenario_id: "adobe_analytics_beacons", category: "Tag Presence Audit", status: "FAIL" }],
      scenarioIds: ["adobe_analytics_beacons"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: true,
      goalsAutoSelectable: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("flags when Define Goals were never saved and cannot be auto-selected", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [{ scenario_id: "form_tracking_1_formStart", status: "FAIL" }],
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: false,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(false)
    expect(dataLayer?.message).toContain("No Define Goals are available")
  })

  it("does not block GTM heal when Define Goals are empty (blueprint auto-generates)", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/login",
      rows: [
        {
          scenario_id: "login_tracking",
          interaction_filter_key: "login",
          category: "Authentication Interactions",
          status: "FAIL",
        },
      ],
      scenarioIds: ["login_tracking"],
      urlGroups: [
        {
          url: "https://example.com/login",
          allCategories: [{ iterations: [{ scenario_id: "gtm_tag_presence", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: false,
      deployPlatform: "gtm",
    })

    expect(result.hasBlockers).toBe(false)
    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(dataLayer?.message).toContain("generate KPI contracts")
  })

  it("flags error page heals with a Page Load KPI hint when goals cannot be auto-selected", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/missing",
      rows: [{ scenario_id: "page404_error_tagging", category: "Error Detection", status: "FAIL" }],
      scenarioIds: ["page404_error_tagging"],
      urlGroups: [
        {
          url: "https://example.com/missing",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: false,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(false)
    expect(dataLayer?.message).toContain("404 Page View")
    expect(dataLayer?.message).toContain("page.*")
  })

  it("passes data layer check when goals can be auto-selected for Launch infrastructure", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [{ scenario_id: "adobe_launch", category: "Tag Presence Audit", status: "FAIL" }],
      scenarioIds: ["adobe_launch"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(dataLayer?.message).toContain("auto-select industry KPI")
  })

  it("passes form/button check when clicks were attempted but tracking did not fire", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "button_tracking_summary",
          category: "Button Click Tracking",
          status: "FAIL",
          details:
            "Button tracking analysis failed: no tracking calls fired for the attempted button/CTA interactions (12 attempts).",
        },
      ],
      scenarioIds: ["button_tracking_summary"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          goalName: "Goal",
          kpiCategoryName: "Traffic and Engagement",
          kpiName: "Click-Through Rate (CTR)",
          metricId: 27,
          metricName: "Internal Campaign Click",
          eventName: "internalcampaignClick",
          dimensions: [
            { name: "Internal Campaign CTA Text", datalayerPaths: ["internalCampaign.ctatext"] },
          ],
          eventPaths: ["internalCampaign.category"],
          hasPageloadTrigger: true,
          triggerTypes: new Set(["pageload"]),
        },
      ],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const formButton = result.checks.find((c) => c.id === "form_button_data_missing")
    expect(formButton?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("flags when no form/button elements were found on page", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "button_tracking_summary",
          category: "Interaction Tracking Audit",
          status: "FAIL",
          details: "no button click interactions could be executed (0 attempts)",
        },
      ],
      scenarioIds: ["button_tracking_summary"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const formButton = result.checks.find((c) => c.id === "form_button_data_missing")
    expect(formButton?.passed).toBe(false)

    const cms = result.checks.find((c) => c.id === "cms_code_changes_required")
    expect(cms?.passed).toBe(false)
  })

  it("passes data layer check for error page when pageload metrics are configured", () => {
    const errorPageMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Site health",
      kpiName: "404 KPI",
      metricId: 42,
      metricName: "404 Page View",
      eventName: "errorPageView",
      dimensions: [{ name: "Requested URL", datalayerPaths: ["page.requestedUrl"] }],
      eventPaths: ["page.pageType"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/",
      rows: [{ scenario_id: "page404_error_tagging", category: "Error Detection", status: "FAIL" }],
      scenarioIds: ["page404_error_tagging"],
      urlGroups: [
        {
          url: "https://example.com/",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [errorPageMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes data layer check for click-to-phone when internalCampaign metrics are configured", () => {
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
      eventPaths: ["internalCampaign.category"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "click_to_phone_tracking",
          category: "Interaction Tracking Audit",
          status: "FAIL",
        },
      ],
      scenarioIds: ["click_to_phone_tracking"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [ctaMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes error page validation when blueprint pageload metrics are auto-selectable", () => {
    const pageLoadMetric: GoalMetricSpec = {
      goalName: "Audit Prescription",
      kpiCategoryName: "Error page",
      kpiName: "Page Load",
      metricId: -100042,
      metricName: "Page Load",
      eventName: "pageLoad",
      dimensions: [{ name: "Page Name", datalayerPaths: ["page.pageName"] }],
      eventPaths: ["page"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/",
      rows: [{ scenario_id: "page404_error_tagging", category: "Error Detection", status: "FAIL" }],
      scenarioIds: ["page404_error_tagging"],
      urlGroups: [
        {
          url: "https://example.com/",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [pageLoadMetric],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes data layer check when industry goals can supplement saved Define Goals", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "button_tracking_summary",
          category: "Button Click Tracking",
          status: "FAIL",
        },
      ],
      scenarioIds: ["button_tracking_summary"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
      goalsAutoSelectable: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(dataLayer?.message).toContain("industry KPI templates")
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes data layer check for button/CTA when internalCampaign metrics are configured", () => {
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
      eventPaths: ["internalCampaign.category"],
      hasPageloadTrigger: true,
      triggerTypes: new Set(["pageload"]),
    }

    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "button_tracking_summary",
          category: "Button Click Tracking",
          status: "FAIL",
        },
      ],
      scenarioIds: ["button_tracking_summary"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [ctaMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes cms check when adobeDataLayer pushes exist but only GA4 beacons fire", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "form_tracking_1_formStart",
          category: "Form & Engagement Tracking Audit",
          status: "FAIL",
          gap_code: "missing_datalayer",
          observed_contract: {
            datalayer_pushes: [{ event: "formStart", form: { name: "Contact", category: "Lead" } }],
            beacons: [{ url: "https://www.google-analytics.com/g/collect?v=2&tid=G-ABC" }],
          },
        },
      ],
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: false,
    })

    const cms = result.checks.find((c) => c.id === "cms_code_changes_required")
    expect(cms?.passed).toBe(true)
    expect(cms?.message).toContain("adobeDataLayer pushes were observed")
  })

  it("passes all checks when Launch, goals, and elements are present", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "form_tracking_1_formStart",
          category: "Form & Engagement Tracking Audit",
          status: "FAIL",
          details: "Form start not tracked",
        },
      ],
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    expect(result.hasBlockers).toBe(false)
    expect(result.blockers).toHaveLength(0)
  })

  it("surfaces weak selector warnings without blocking heal", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/contact",
      rows: [
        {
          scenario_id: "form_tracking_1_formStart",
          interaction_filter_key: "form_start",
          status: "FAIL",
          element_metadata: {
            selector: "form.shared",
            selector_unique: false,
            selector_source: "class",
          },
        } as AdobeHealValidationRow,
      ],
      scenarioIds: ["form_tracking_1_formStart"],
      urlGroups: [
        {
          url: "https://example.com/contact",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [baseMetric],
      goalsLoaded: true,
      goalsConfigured: true,
    })

    expect(result.selectorWarnings?.length).toBeGreaterThan(0)
    expect(result.selectorWarnings?.[0]).toContain("could not be verified unique")
    // Advisory only — never folded into prerequisite checks/blockers.
    expect(
      result.checks.some((c) => c.message.includes("could not be verified unique"))
    ).toBe(false)
  })

  it("blocks inject when click heal has no site push and contract is not confirmed", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://xerabank.xerago.com/contact.html",
      rows: [
        {
          scenario_id: "cta_interaction_2b6c06205cbcc839",
          category: "Button Click Tracking",
          status: "FAIL",
          gap_code: "missing_datalayer",
          interaction_filter_key: "button_click",
          scenario_title: '<button> "Subscribe"',
        } as AdobeHealValidationRow,
      ],
      scenarioIds: ["cta_interaction_2b6c06205cbcc839"],
      urlGroups: [
        {
          url: "https://xerabank.xerago.com/contact.html",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          ...baseMetric,
          metricId: 11,
          metricName: "Button Click",
          eventName: "clickInteraction",
          eventPaths: ["clickInteraction.label"],
          dimensions: [
            { name: "CTA Text", datalayerPaths: ["clickInteraction.label"] },
          ],
          triggerTypes: new Set(["click"]),
        },
      ],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: true,
    })

    const inject = result.checks.find((c) => c.id === "inject_event_not_approved")
    expect(inject?.passed).toBe(false)
    expect(inject?.message).toContain("Inject blocked")
    expect(result.canConfirmAutoSelectedContract).toBe(true)
    expect(result.launchBlockers.some((b) => b.id === "inject_event_not_approved")).toBe(true)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
    expect(result.hasBlockers).toBe(true)
  })

  it("passes inject approval when auto-selected click contract is confirmed", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://xerabank.xerago.com/contact.html",
      rows: [
        {
          scenario_id: "cta_interaction_2b6c06205cbcc839",
          category: "Button Click Tracking",
          status: "FAIL",
          gap_code: "missing_datalayer",
          interaction_filter_key: "button_click",
        } as AdobeHealValidationRow,
      ],
      scenarioIds: ["cta_interaction_2b6c06205cbcc839"],
      urlGroups: [
        {
          url: "https://xerabank.xerago.com/contact.html",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          ...baseMetric,
          metricId: 11,
          metricName: "Button Click",
          eventName: "clickInteraction",
          eventPaths: ["clickInteraction.label"],
          dimensions: [
            { name: "CTA Text", datalayerPaths: ["clickInteraction.label"] },
          ],
          triggerTypes: new Set(["click"]),
        },
      ],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: true,
      defineGoalsContractConfirmed: true,
    })

    const inject = result.checks.find((c) => c.id === "inject_event_not_approved")
    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(inject?.passed).toBe(true)
    expect(dataLayer?.passed).toBe(true)
    expect(result.canConfirmAutoSelectedContract).toBe(false)
    expect(result.launchBlockers.length).toBe(0)
    expect(result.blockers.some((b) => b.id === "cms_code_changes_required")).toBe(false)
  })

  it("passes inject approval when Define Goals are saved for a missing-datalayer click", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://xerabank.xerago.com/contact.html",
      rows: [
        {
          scenario_id: "cta_interaction_2b6c06205cbcc839",
          category: "Button Click Tracking",
          status: "FAIL",
          gap_code: "missing_datalayer",
          interaction_filter_key: "button_click",
        } as AdobeHealValidationRow,
      ],
      scenarioIds: ["cta_interaction_2b6c06205cbcc839"],
      urlGroups: [
        {
          url: "https://xerabank.xerago.com/contact.html",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          ...baseMetric,
          metricId: 11,
          metricName: "Button Click",
          eventName: "clickInteraction",
          eventPaths: ["clickInteraction.label"],
          dimensions: [
            { name: "CTA Text", datalayerPaths: ["clickInteraction.label"] },
          ],
          triggerTypes: new Set(["click"]),
        },
      ],
      goalsLoaded: true,
      goalsConfigured: true,
      goalsAutoSelectable: false,
    })

    const inject = result.checks.find((c) => c.id === "inject_event_not_approved")
    expect(inject?.passed).toBe(true)
    expect(result.launchBlockers.some((b) => b.id === "inject_event_not_approved")).toBe(false)
  })

  it("passes Define Goals check for CDP vertical scroll when a scrollDepth metric exists", () => {
    const scrollMetric: GoalMetricSpec = {
      goalName: "Engagement",
      kpiCategoryName: "Scroll",
      kpiName: "Scroll Depth",
      metricId: 42,
      metricName: "Scroll Depth",
      eventName: "scrollDepth",
      dimensions: [{ name: "Scroll Percent", datalayerPaths: ["scroll.percent"] }],
      eventPaths: ["scroll.percent"],
      triggerTypes: new Set(["scroll"]),
    }
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://xerabank.xerago.com/index.html",
      rows: [
        {
          scenario_id: "cdp_launch_scroll",
          scenario_title: "Adobe Analytics Scroll Depth Tracking",
          category: "Scroll Interactions",
          interaction_filter_key: "scroll",
          status: "FAIL",
        },
      ],
      scenarioIds: ["cdp_launch_scroll"],
      urlGroups: [
        {
          url: "https://xerabank.xerago.com/index.html",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [scrollMetric],
      goalsLoaded: true,
      goalsConfigured: true,
      goalsAutoSelectable: false,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(true)
  })

  it("blocks vertical scroll heal when saved goals have no Scroll metric", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://xerabank.xerago.com/index.html",
      rows: [
        {
          scenario_id: "cdp_launch_scroll",
          category: "Scroll Interactions",
          interaction_filter_key: "scroll",
          status: "FAIL",
        },
      ],
      scenarioIds: ["cdp_launch_scroll"],
      urlGroups: [
        {
          url: "https://xerabank.xerago.com/index.html",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [
        {
          ...baseMetric,
          metricId: 11,
          metricName: "Button Click",
          eventName: "clickInteraction",
          eventPaths: ["clickInteraction.label"],
          dimensions: [{ name: "CTA Text", datalayerPaths: ["clickInteraction.label"] }],
          triggerTypes: new Set(["click"]),
        },
      ],
      goalsLoaded: true,
      goalsConfigured: true,
      goalsAutoSelectable: false,
    })

    const dataLayer = result.checks.find((c) => c.id === "data_layer_values_missing")
    expect(dataLayer?.passed).toBe(false)
    expect(dataLayer?.message).toContain("No heal-ready Define Goals metrics match")
  })
})

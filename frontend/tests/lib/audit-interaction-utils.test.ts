import {
  deriveInteractionType,
  enrichAuditRow,
  shouldShowTechnicalFix,
  extractGoalMetricsFromProject,
  getAuditDetailDisplay,
  getMistrackedDetailDisplay,
  parseInteractionLabel,
  toPlainDisplayLabel,
  buildClickMetadataSummary,
  buildAepMetadataSummary,
  buildScopedInteractionMetadataSummary,
  resolveExpectedEventNameForRow,
  buildStructuredElementMetadata,
  buildInfrastructureMetadata,
  buildTechnicalFixSnippet,
  formatTechnicalFixWithDeploymentGuidance,
  findMatchingGoalMetric,
  readGapDetails,
  resolveRowInteractionFilterKey,
  type GoalMetricSpec,
} from "../../lib/audit-interaction-utils"
import { setAuditInteractionFilters } from "../../lib/audit-interaction-filter-config"
import { setHealInteractionMappings } from "../../lib/heal-interaction-config"
import { defaultHealInteractionMappingsForTests } from "../fixtures/heal-interaction-config.fixture"

describe("audit-interaction-utils", () => {
  beforeEach(() => {
    setHealInteractionMappings(defaultHealInteractionMappingsForTests())
  })
  it("parses CTA label from details", () => {
    expect(
      parseInteractionLabel('CTA "Talk to Us" was clicked but no GA4 collect hit was detected')
    ).toBe("Talk to Us")
  })

  it("strips HTML tags from Tracking Event / interaction labels", () => {
    expect(toPlainDisplayLabel('<button> "Slide 2"')).toBe("Slide 2")
    expect(toPlainDisplayLabel('<a> "View All Articles"')).toBe("View All Articles")
    expect(toPlainDisplayLabel('<a> "Read More ?"')).toBe("Read More ?")
    expect(toPlainDisplayLabel('<button> [aria-label="Subscribe"]')).toBe("Subscribe")
    expect(toPlainDisplayLabel("<cta>")).toBe("cta")
    expect(
      parseInteractionLabel("", [], "Button Click Tracking", {
        control_label: '<button> "Subscribe"',
      })
    ).toBe("Subscribe")
    expect(
      enrichAuditRow(
        {
          scenario_id: "cta_interaction_1",
          scenario_title: "Button Click Tracking",
          category: "Interaction Tracking",
          status: "FAIL",
          details: 'Target Element: <button> "Slide 2"',
          element_metadata: { control_label: '<button> "Slide 2"' },
        },
        "https://example.com",
        [],
        "adobe_analytics",
        "Missing"
      ).interaction
    ).toBe("Slide 2")
  })

  it("uses Scroll Depth Tracking as interaction label (not em dash)", () => {
    expect(parseInteractionLabel("", [], "Scroll Depth Tracking")).toBe("Scroll Depth Tracking")
  })

  it("uses scenario title as fallback interaction label", () => {
    expect(parseInteractionLabel("", [], "Button Click Tracking")).toBe("Button Click Tracking")
  })

  it("does not leak the tracking count as the label (probe rows)", () => {
    // Image-click probe rows carry details "Tracking calls after interaction: N" — the label
    // must fall back to the scenario title, not display CTA "2" / CTA "0".
    expect(
      parseInteractionLabel("Tracking calls after interaction: 2", [], "Image Click Tracking")
    ).toBe("Image Click Tracking")
    expect(
      parseInteractionLabel(
        "Tracking calls after interaction: 0",
        ["Tracking calls after interaction: 0"],
        "Image Click Tracking"
      )
    ).toBe("Image Click Tracking")
  })

  it("prefers the probe's Control evidence line as the label", () => {
    expect(
      parseInteractionLabel(
        "Tracking calls after interaction: 2",
        ["Control: Matt Black", "Method: interaction_inventory"],
        "Image Click Tracking"
      )
    ).toBe("Matt Black")
  })

  it("prefers control_label from element_metadata over regex parsing", () => {
    expect(
      parseInteractionLabel("", [], "Generic Title", { control_label: "Call Us" })
    ).toBe("Call Us")
  })

  it("does not parse probe telemetry as interaction label", () => {
    expect(
      parseInteractionLabel("Tracking calls after interaction: 0", [], "Hover Animation Tracking")
    ).toBe("Hover Animation Tracking")
  })

  it("builds metadata from element_metadata without evidence parsing", () => {
    const summary = buildClickMetadataSummary({
      scenario_id: "click_to_phone_tracking",
      element_metadata: {
        placement_id: "header_nav",
        section_heading: "Contact",
        control_label: "Call Us",
      },
    })
    expect(summary).toContain("Placement: header_nav")
    expect(summary).toContain('Section: "Contact"')
    expect(summary).toContain('CTA: "Call Us"')
  })

  it("shows technical fix only for Dark Data, Mistracked, and Unutilized", () => {
    expect(shouldShowTechnicalFix("FAIL")).toBe(true)
    expect(shouldShowTechnicalFix("WARN")).toBe(true)
    expect(shouldShowTechnicalFix("ORPHAN")).toBe(true)
    expect(shouldShowTechnicalFix("PASS")).toBe(false)
    expect(shouldShowTechnicalFix("INFO")).toBe(false)
  })

  it("omits technical fix for Accurate (PASS) rows", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "ga4_page_view_coverage",
        scenario_title: "GA4 page_view coverage",
        category: "Tag Presence Audit",
        status: "PASS",
        details: "GA4 page_view detected on this page",
      },
      "https://example.com/page",
      [],
      "gtm",
      "Accurate"
    )
    expect(enriched.issueType).toBe("Accurate")
    expect(enriched.technicalFix).toBe("")
    expect(enriched.technicalFixAvailable).toBe(false)
  })

  it("enriches scroll scenario row with expected event in Tracking Event column for GTM", () => {
    const scrollMetric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Engagement",
      kpiName: "Scroll KPI",
      metricId: 5,
      metricName: "Scroll Depth",
      eventName: "scrollDepth",
      dimensions: [{ name: "Scroll Percent", datalayerPaths: ["scroll.percent"] }],
      eventPaths: ["scroll.percent"],
      triggerTypes: new Set(["scroll"]),
    }

    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        scenario_title: "Scroll Depth Tracking",
        category: "Form & Engagement Tracking Audit",
        status: "WARN",
        interaction_filter_key: "scroll",
        details:
          "Scroll depth analysis completed; not all 25/50/75/100% milestones were observed in GA4 payloads.",
      },
      "https://example.com/page",
      [scrollMetric],
      "gtm",
      "Mistracked"
    )
    expect(enriched.interactionType.toLowerCase()).toContain("scroll")
    expect(enriched.interaction).toBe("scroll")
    expect(enriched.metadata).toBe("page is https://example.com/page")
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("dataLayer.push")
  })

  it("formats technical fix snippets as numbered deployment steps", () => {
    const gtmOut = formatTechnicalFixWithDeploymentGuidance('dataLayer.push({ "event": "formLoad" });', true)
    expect(gtmOut).toContain("Step 1: Include this data layer snippet on the website (site template or GTM tag):")
    expect(gtmOut).toContain("dataLayer.push")
    expect(gtmOut).toContain("Step 2: Publish the GTM container.")
    expect(gtmOut).toContain("Step 3: Validate the implementation in Tag Assistant or the network tab.")

    const adobeOut = formatTechnicalFixWithDeploymentGuidance(
      'adobeDataLayer.push({ "event": "formLoad" });',
      false
    )
    expect(adobeOut).toContain("Step 1: Include this data layer snippet on the website (site code or Adobe Launch rule):")
    expect(adobeOut).toContain("Step 2: Publish the Launch library / AppMeasurement build.")
    expect(adobeOut).toContain("Step 3: Validate in the debugger or network tab.")
  })

  it("formats Mistracked detail as Current vs Expected for missing GA4 parameters", () => {
    const out = getMistrackedDetailDisplay(
      "ga4_events_without_parameters",
      "On this page load call, the custom event parameter is missing.",
      "Some GA4 events fire without custom event parameters (ep.*)",
      "Add meaningful ep.* parameters to non-page_view events.",
      "WARN",
      [{ kind: "missing_parameters", event_name: "click", parameters: ["ep.event_category", "ep.event_label"] }]
    )
    expect(out).toContain("Current: Missing GA4 custom parameters: ep.event_category, ep.event_label")
    expect(out).toContain(
      "Expected: This GA4 collect call is missing custom event parameters (ep.*) such as page_location, page_title, or page_referrer."
    )
  })

  it("uses recommendation as Expected fallback for unmapped Mistracked scenarios", () => {
    const out = getMistrackedDetailDisplay(
      "gtm_cta_tracking_unknown_event",
      "CTA click used an unexpected GA4 event name.",
      "legacy details",
      "Use a consistent GA4 event name for CTA clicks.",
      "WARN"
    )
    expect(out).toContain("Current: CTA click used an unexpected GA4 event name.")
    expect(out).toContain("Expected: Use a consistent GA4 event name for CTA clicks.")
  })

  it("leaves Accurate detail unchanged (no Current/Expected)", () => {
    const out = getMistrackedDetailDisplay(
      "ga4_page_view_coverage",
      "GA4 page_view detected on this page",
      "raw",
      "No action needed",
      "PASS"
    )
    expect(out).toBe("GA4 page_view detected on this page")
    expect(out).not.toContain("Current:")
    expect(out).not.toContain("Expected:")
  })

  it("returns live-evidence detail for GA4 page-load scenarios when gap_details present", () => {
    expect(
      getAuditDetailDisplay(
        "ga4_events_without_parameters",
        undefined,
        "Some GA4 events fire without custom event parameters (ep.*)",
        [{ event_name: "scroll", parameters: ["ep.*"] }]
      )
    ).toBe("Missing GA4 custom parameters: ep.*")
    expect(
      getAuditDetailDisplay(
        "ga4_multiple_properties",
        undefined,
        "Multiple distinct GA4 measurement IDs detected",
        [{ measurement_id: "G-AAA" }, { measurement_id: "G-BBB" }]
      )
    ).toBe("Multiple GA4 measurement IDs detected: G-AAA, G-BBB")
    expect(
      getAuditDetailDisplay(
        "ga4_duplicate_events",
        undefined,
        "Some GA4 events are firing more than once per page load.",
        [{ event_name: "page_view", count: 2 }]
      )
    ).toBe("A duplicate page_view call occurred while loading this page.")
    expect(getAuditDetailDisplay("ga4_duplicate_events", "Custom UI copy", "legacy")).toBe(
      "Custom UI copy"
    )
  })

  it("falls back to generic GA4 copy when no structured gap_details", () => {
    expect(
      getAuditDetailDisplay(
        "ga4_events_without_parameters",
        undefined,
        "Some GA4 events fire without custom event parameters (ep.*)"
      )
    ).toBe(
      "While loading this page, the GA4 call is missing required custom parameters."
    )
  })

  it("shows plain-language GTM click detail with button name", () => {
    expect(
      getAuditDetailDisplay(
        "gtm_cta_tracking_missing",
        undefined,
        "Expected GA4/data layer event 'cta_click'; observed: internalcampaignClick",
        {
          control_label: "VIEW PROFILE",
          section_heading: "Arun Mehta",
        },
        "GTM Button Click - VIEW PROFILE",
        undefined,
        "FAIL"
      )
    ).toBe(
      'While clicking "VIEW PROFILE", no matching GA4 call was observed for this interaction.'
    )
  })

  it("prefers ui_details over technical gap_details for prescriptive CTA rows", () => {
    expect(
      getAuditDetailDisplay(
        "gtm_cta_tracking",
        'While clicking "Talk to Us", no GA4 calls were observed.',
        "Expected GA4/data layer event 'cta_click'; observed: formLoad",
        ["Expected GA4/data layer event 'cta_click'; observed: formLoad"]
      )
    ).toBe('While clicking "Talk to Us", no GA4 calls were observed.')
  })

  it("shows simple page_view failure detail", () => {
    expect(
      getAuditDetailDisplay(
        "ga4_page_view_coverage",
        undefined,
        "GA4 page_view event is not detected on this page",
        undefined,
        undefined,
        undefined,
        "FAIL"
      )
    ).toBe("While loading this page, the page_view call did not occur.")
  })

  it("shows simple scroll mistracked detail", () => {
    expect(
      getAuditDetailDisplay(
        "scroll_depth_tracking",
        undefined,
        "Scroll depth analysis completed; not all 25/50/75/100% milestones were observed in GA4 payloads.",
        undefined,
        undefined,
        undefined,
        "WARN"
      )
    ).toBe(
      "Scroll calls were observed, but scroll depth milestones (25%, 50%, 75%, and 100%) were not all captured."
    )
  })

  it("prefers selector over fallback hover label in structured metadata", () => {
    const md = buildStructuredElementMetadata({
      element_metadata: {
        control_label: "hover_animation #1",
        selector: ".hero-banner img",
        interaction_kind: "hover_animation",
      },
    })
    expect(md).toContain("Selector: .hero-banner img")
    expect(md).not.toContain('Element: "hover_animation"')
  })

  it("marks last-resort hover fallback label when no selector", () => {
    const md = buildStructuredElementMetadata({
      element_metadata: {
        control_label: "hover_animation #1",
        interaction_kind: "hover_animation",
      },
    })
    expect(md).toContain("Element: hover_animation #1 (fallback label)")
  })

  it("builds infrastructure metadata with host and page from source_url", () => {
    const md = buildInfrastructureMetadata(
      {
        scenario_id: "ga4_page_view_coverage",
        details: "GA4 page_view detected on this page",
        evidence: ["page_view hit"],
      },
      "https://xerabank.xerago.com/"
    )
    expect(md).toContain("Host: xerabank.xerago.com")
    expect(md).toContain("Page: /")
    expect(md).not.toContain("[xerabank")
  })

  it("strips legacy bracketed page label from infrastructure details", () => {
    const md = buildInfrastructureMetadata(
      {
        scenario_id: "ga4_page_view_coverage",
        details: "[xerabank.xerago.com/] GA4 page_view detected on this page",
        element_metadata: { page_host: "xerabank.xerago.com", page_path: "/" },
      },
      "https://xerabank.xerago.com/"
    )
    expect(md).toContain("GA4 page_view detected on this page")
    expect(md).toContain("Host: xerabank.xerago.com")
    expect(md).not.toContain("[xerabank")
  })

  it("readGapDetails preserves structured objects", () => {
    const gap = readGapDetails({
      gap_details: [{ event_name: "click", parameters: ["ep.value"] }],
    })
    expect(gap).toHaveLength(1)
    expect(gap[0]).toEqual({ event_name: "click", parameters: ["ep.value"] })
  })

  it("derives Click for gtm cta scenarios", () => {
    expect(
      deriveInteractionType("gtm_cta_tracking_missing", "Interaction Tracking Audit", "")
    ).toBe("Click")
  })

  it("derives Page Load for ga4_* and platform audit rows", () => {
    expect(deriveInteractionType("ga4_events_without_parameters", "Tag Firing Behavior", "")).toBe(
      "Page Load"
    )
    expect(deriveInteractionType("ga4_multiple_properties", "Tag Presence Audit", "")).toBe("Page Load")
    expect(deriveInteractionType("ga4_duplicate_events", "Tag Firing Behavior", "")).toBe("Page Load")
    expect(deriveInteractionType("ga4_page_view_coverage", "Tag Presence Audit", "")).toBe("Page Load")
    expect(deriveInteractionType("gtm_tag_presence", "Tag Presence Audit", "GTM Tag Presence Audit")).toBe(
      "Page Load"
    )
    expect(
      deriveInteractionType("gtm_library_validation", "Library Validation", "GTM Library Validation")
    ).toBe("Page Load")
    expect(deriveInteractionType("gtm_error_detection", "Error Detection", "GTM / GA4 Error Detection")).toBe(
      "Page Load"
    )
    expect(deriveInteractionType("anything", "Tracking Stability Audit", "Tracking stability")).toBe("Page Load")
    expect(deriveInteractionType("anything", "Tag Firing Behavior", "Excessive firing")).toBe("Page Load")
  })

  it("derives Hover when scenario mentions hover", () => {
    expect(deriveInteractionType("gtm_hover_tracking", "Interaction Tracking Audit", "CTA hover")).toBe("Hover")
  })

  it("builds technical fix from goals metrics", () => {
    const metrics = extractGoalMetricsFromProject({
      goals: [
        {
          goal_name: "G1",
          kpi_categories: [
            {
              kpi_category_name: "Engagement",
              kpis: [
                {
                  kpi_name: "CTA",
                  metrics: [
                    {
                      metric_id: 1,
                      metric_name: "CTA Click",
                      events: [
                        {
                          datalayer_event_name: "cta_click",
                          event_trigger_type: "Click",
                          datalayer_path: ["internalCampaign.ctatext", "internalCampaign.category"],
                        },
                      ],
                    },
                  ],
                  dimensions: [
                    { dimension_name: "Link Text" },
                    { dimension_name: "Link URL" },
                  ],
                },
              ],
            },
          ],
        },
      ],
    })
    const metric = findMatchingGoalMetric(metrics, {
      scenario_id: "gtm_cta_tracking_missing",
      category: "Interaction Tracking Audit",
    })
    expect(metric?.eventName).toBe("cta_click")
    const { snippet, available } = buildTechnicalFixSnippet(metric, {
      isGtm: true,
      interactionLabel: "Talk to Us",
    })
    expect(available).toBe(true)
    expect(snippet).toContain("dataLayer.push")
    expect(snippet).toContain("Talk to Us")
    expect(snippet).toContain("Step 2: Publish the GTM container.")
    expect(snippet).toContain("Step 3:")
  })

  it("builds click metadata from section heading and CTA label", () => {
    const md = buildClickMetadataSummary({
      scenario_id: "cta_interaction_1",
      details: 'Target Element: <a> "Talk to Us"',
      evidence: ['Section: "Grow with Confidence"', 'Button: <a> "Talk to Us" [section="Grow with Confidence"]'],
    })
    expect(md).toContain('Section: "Grow with Confidence"')
    expect(md).toContain('CTA: "Talk to Us"')
    expect(md).not.toContain("button/link")
  })

  it("simplifies prescriptive CTA detail for older audit rows", () => {
    const out = getAuditDetailDisplay(
      "aep_cta_1",
      undefined,
      "Prescriptive audit: FAIL (missing_tracking)",
      { control_label: "Sign In", section_heading: "Header" },
      "AEP Button Click - Sign In"
    )
    expect(out).toBe('While clicking "Sign In" in "Header", no AEP Edge calls were observed.')
  })

  it("shows scoped tab and dropdown detail with control label and call count", () => {
    expect(
      getAuditDetailDisplay(
        "tabs_tracking",
        undefined,
        "Tracking calls after interaction: 2",
        {
          control_label: "General",
          section_heading: "Account Details",
          interaction_filter_key: "tabs",
        },
        undefined,
        undefined,
        "PASS",
        undefined,
        "aep_websdk"
      )
    ).toBe(
      'While clicking the tab "General" in "Account Details", 2 AEP Edge calls were observed.'
    )

    expect(
      getAuditDetailDisplay(
        "dropdown_menu_tracking",
        undefined,
        "Tracking calls after interaction: 2",
        {
          control_label: "Products",
          section_heading: "Navigation",
          interaction_filter_key: "dropdown",
        },
        undefined,
        undefined,
        "PASS",
        undefined,
        "aep_websdk"
      )
    ).toBe(
      'While clicking the dropdown menu "Products" in "Navigation", 2 AEP Edge calls were observed.'
    )

    expect(
      getAuditDetailDisplay(
        "popup_tracking",
        undefined,
        "Tracking calls after interaction: 2",
        {
          control_label: "View Profile",
          section_heading: "Arun Mehta",
          interaction_filter_key: "popup",
        },
        undefined,
        undefined,
        "PASS",
        undefined,
        "aep_websdk"
      )
    ).toBe(
      'While opening the pop up menu "View Profile" in "Arun Mehta", 2 AEP Edge calls were observed.'
    )
  })

  it("enriches popup audit row metadata from control label and section", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "popup_tracking",
        interaction_filter_key: "popup",
        element_metadata: {
          control_label: "View Profile",
          section_heading: "Arun Mehta",
        },
      },
      "http://localhost:8001/about.html",
      [],
      "aep_websdk",
      "Accurate"
    )
    expect(enriched.metadata).toContain("View Profile")
    expect(enriched.metadata).toContain("Arun Mehta")
  })

  it("rewrites legacy GA4 ui_details for Adobe Launch audits", () => {
    expect(
      getAuditDetailDisplay(
        "cta_interaction_1",
        'While clicking "About Us", no GA4 calls were observed.',
        "No analytics beacons or data layer pushes captured after interaction",
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "adobe_launch"
      )
    ).toBe('While clicking "About Us", no Adobe Analytics beacons were observed.')
  })

  it("rewrites GTM/GA4 beacon details to Adobe Analytics on Adobe audits", () => {
    expect(
      getAuditDetailDisplay(
        "page_load",
        undefined,
        "No GTM/GA4 page view beacon observed after load.",
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "adobe_launch"
      )
    ).toBe("No Adobe Analytics page view beacon observed after load.")
    expect(
      getAuditDetailDisplay(
        "button_click",
        "No GTM/GA4 beacon observed after this interaction.",
        undefined,
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "launch"
      )
    ).toBe("No Adobe Analytics beacon observed after this interaction.")
  })

  it("rewrites GTM/GA4 beacon details to AEP on AEP audits", () => {
    expect(
      getAuditDetailDisplay(
        "page_load",
        undefined,
        "No GTM/GA4 page view beacon observed after load.",
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "aep_websdk"
      )
    ).toBe("No AEP page view beacon observed after load.")
  })

  it("keeps GTM/GA4 beacon details on GTM audits", () => {
    expect(
      getAuditDetailDisplay(
        "page_load",
        undefined,
        "No GTM/GA4 page view beacon observed after load.",
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "gtm"
      )
    ).toBe("No GTM/GA4 page view beacon observed after load.")
  })

  it("keeps GA4 ui_details for GTM audits", () => {
    expect(
      getAuditDetailDisplay(
        "gtm_cta_tracking",
        'While clicking "Talk to Us", no GA4 calls were observed.',
        undefined,
        undefined,
        undefined,
        undefined,
        "FAIL",
        undefined,
        "gtm"
      )
    ).toBe('While clicking "Talk to Us", no GA4 calls were observed.')
  })

  it("builds AEP CTA metadata from element_metadata and scenario title", () => {
    const md = buildClickMetadataSummary({
      scenario_id: "aep_cta_3",
      scenario_title: "AEP Button Click - Shop Women's",
      element_metadata: {
        section_heading: "WHAT'S NEW",
        control_label: "Shop Women's",
        placement_id: "hero",
      },
    })
    expect(md).toContain(`Section: "WHAT'S NEW"`)
    expect(md).toContain(`CTA: "Shop Women's"`)
    expect(md).toContain("Placement: Hero")
  })

  it("buildScopedInteractionMetadataSummary shows CTA and section for Button click only", () => {
    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "aep_cta_1",
          element_metadata: {
            control_label: "Sign In",
            section_heading: "Header",
          },
        },
        "Button click"
      )
    ).toBe("cta is Sign In section is Header")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "aep_cta_1",
          element_metadata: {
            action_label: "View Profile",
            control_label: "View Profile",
            section_heading: "Arun Mehta",
          },
        },
        "Button click"
      )
    ).toBe("cta is View Profile section is Arun Mehta")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "aep_form_start_1",
          element_metadata: { control_label: "Form 1", section_heading: "Contact Us" },
        },
        "Form"
      )
    ).toBe("form is Form 1 section is Contact Us")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "click_to_phone_tracking",
          interaction_filter_key: "click_phone",
          element_metadata: {
            control_label: "+91 1800 123 4567",
            section_heading: "Contact",
          },
        },
        "Click to phone"
      )
    ).toBe("cta is +91 1800 123 4567 section is Contact")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "click_to_whatsapp_tracking",
          interaction_filter_key: "click_whatsapp",
          element_metadata: {
            control_label: "Chat on WhatsApp",
            section_heading: "Support",
          },
        },
        "Click to WhatsApp"
      )
    ).toBe("cta is Chat on WhatsApp section is Support")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "dropdown_menu_tracking",
          interaction_filter_key: "dropdown",
          element_metadata: {
            control_label: "Products",
            section_heading: "Navigation",
          },
        },
        "Dropdown menus"
      )
    ).toBe("cta is Products section is Navigation")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "tabs_tracking",
          interaction_filter_key: "tabs",
          element_metadata: {
            control_label: "General",
            section_heading: "Account Details",
          },
        },
        "Tabs"
      )
    ).toBe("tab is General section is Account Details")

    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "scroll_depth_tracking",
          interaction_filter_key: "scroll",
          element_metadata: { control_label: "Scroll depth" },
          source_url: "https://example.com/about",
        },
        "Vertical scroll",
        "https://example.com/about"
      )
    ).toBe("page is https://example.com/about")
  })

  it("enrichAuditRow uses scoped metadata rules for aep_websdk audits", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "aep_cta_2",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        interaction_filter_key: "button_click",
        element_metadata: {
          control_label: "Shop Women's",
          section_heading: "WHAT'S NEW",
        },
        expected_contract: {
          interaction_filter_key: "button_click",
          datalayer_event_name: "web.webinteraction.linkClicks",
        },
      },
      "https://example.com/about.html",
      [],
      "aep_websdk",
      "Dark Data"
    )
    expect(enriched.metadata).toBe(`cta is Shop Women's section is WHAT'S NEW`)
    expect(enriched.interaction).toBe("web.webinteraction.linkClicks")
    expect(["Button click", "button_click"]).toContain(enriched.interactionType)
  })

  it("enrichAuditRow shows tab metadata for aep_websdk tab rows", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "tabs_tracking",
        category: "Interaction Tracking Audit",
        status: "PASS",
        interaction_filter_key: "tabs",
        element_metadata: {
          control_label: "Loans",
          section_heading: "Account Details",
        },
        expected_contract: {
          interaction_filter_key: "tabs",
          datalayer_event_name: "tabInteraction",
        },
      },
      "https://example.com/contact.html",
      [],
      "aep_websdk",
      "Accurate"
    )
    expect(enriched.metadata).toBe("tab is Loans section is Account Details")
    expect(enriched.interaction).toBe("tabInteraction")
  })

  it("resolveExpectedEventNameForRow maps GTM form and AEP click rows", () => {
    expect(
      resolveExpectedEventNameForRow(
        {
          scenario_id: "gtm_form_start",
          interaction_filter_key: "form",
        },
        "gtm"
      )
    ).toBe("formStart")

    expect(
      resolveExpectedEventNameForRow(
        {
          scenario_id: "aep_cta_1",
          interaction_filter_key: "button_click",
        },
        "aep_websdk"
      )
    ).toBe("web.webinteraction.linkClicks")

    expect(
      resolveExpectedEventNameForRow(
        {
          scenario_id: "scroll_depth_tracking",
          details:
            "Expected GA4/data layer event 'scroll'; observed: Scroll Depth, internalcampaignClick",
        },
        "gtm"
      )
    ).toBe("scroll")
  })

  it("resolveExpectedEventNameForRow uses standardized Adobe labels instead of control text", () => {
    expect(
      resolveExpectedEventNameForRow(
        {
          scenario_id: "cdp_launch_horizontal_scroll",
          scenario_title: "Horizontal scroll - Featured offers",
          interaction_filter_key: "horizontal_scroll",
        },
        "launch"
      )
    ).toBe("Adobe Analytics Horizontal Scroll")

    expect(
      resolveExpectedEventNameForRow(
        {
          scenario_id: "cdp_launch_button_click_1",
          scenario_title: "Button Click - Premium Savings",
          interaction_filter_key: "button_click",
        },
        "launch"
      )
    ).toBe("Adobe Analytics Button Click")
  })

  it("AEP Tracking Event ignores GA4-style internalcampaignClick contracts", () => {
    for (const key of ["click_to_top", "click_phone", "click_whatsapp", "text_link"]) {
      expect(
        resolveExpectedEventNameForRow(
          {
            scenario_id: `aep_${key}`,
            interaction_filter_key: key,
            expected_contract: {
              interaction_filter_key: key,
              datalayer_event_name: "internalcampaignClick",
            },
          },
          "aep_websdk"
        )
      ).toBe("web.webinteraction.linkClicks")
    }
  })

  it("resolveExpectedEventNameForRow maps each AEP form phase to its eventType", () => {
    const cases: Array<[string, string]> = [
      ["aep_form_start_1", "web.webinteraction.formStart"],
      ["aep_form_submit_1", "web.webinteraction.formSubmit"],
      ["aep_form_field_error_1", "web.webinteraction.formError"],
      ["aep_form_view_1", "web.webinteraction.formView"],
      ["aep_form_abandon_1", "web.webinteraction.formAbandon"],
    ]
    for (const [scenarioId, expected] of cases) {
      expect(
        resolveExpectedEventNameForRow(
          {
            scenario_id: scenarioId,
            interaction_filter_key: "form",
          },
          "aep_websdk"
        )
      ).toBe(expected)
    }
  })

  it("resolveExpectedEventNameForRow maps AEP input subtypes including Not Present rows", () => {
    const cases: Array<[string, string]> = [
      ["radio_button_selection", "web.webinteraction.fieldChange"],
      ["checkbox_selection", "web.webinteraction.fieldChange"],
      ["text_input", "web.webinteraction.fieldChange"],
      ["date_picker", "web.webinteraction.fieldChange"],
      ["otp_input", "web.webinteraction.fieldChange"],
      ["file_upload", "web.webinteraction.fileUpload"],
      ["search", "web.webinteraction.internalSearch"],
    ]
    for (const [filterKey, expected] of cases) {
      expect(
        resolveExpectedEventNameForRow(
          {
            scenario_id: `${filterKey}_tracking`,
            interaction_filter_key: filterKey,
            status: "INFO",
            details: "No control was found on this page to exercise.",
          },
          "aep_websdk"
        )
      ).toBe(expected)
    }
  })

  it("enrichAuditRow uses scoped metadata rules for GTM audits", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "gtm_cta_2",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        interaction_filter_key: "button_click",
        element_metadata: {
          control_label: "Apply Now",
          section_heading: "Personal Loans",
        },
      },
      "https://example.com/loans.html",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.metadata).toBe('cta is Apply Now section is Personal Loans')
    expect(enriched.interaction).toBe("cta_click")
  })

  it("enrichAuditRow shows page URL for scroll interactions", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        category: "Scroll Depth Audit",
        status: "FAIL",
        interaction_filter_key: "scroll",
        element_metadata: { control_label: "Scroll depth" },
      },
      "https://example.com/",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.metadata).toBe("page is https://example.com/")
  })

  it("enrichAuditRow shows page URL for AEP scroll interactions", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        category: "Scroll Depth Audit",
        status: "FAIL",
        interaction_filter_key: "scroll",
        element_metadata: { control_label: "Scroll depth" },
      },
      "https://example.com/",
      [],
      "aep_websdk",
      "Dark Data"
    )
    expect(enriched.metadata).toBe("page is https://example.com/")
  })

  it("builds button_click_tracking metadata from a single tag context (not all CTAs)", () => {
    const md = buildClickMetadataSummary({
      scenario_id: "button_click_tracking",
      evidence: [
        'CTA: "Talk to Us" | Section: "Grow with Confidence"',
        'CTA: "Explore Business" | Section: "Grow with Confidence"',
      ],
    })
    expect(md).toContain('CTA: "Talk to Us"')
    expect(md).toContain('Section: "Grow with Confidence"')
    expect(md).not.toContain("Explore Business")
    expect(md).not.toContain("→")
  })

  it("Adobe Launch metadata shows page URL for scroll rows", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        scenario_title: "Scroll Depth Tracking",
        category: "Form & Engagement Tracking Audit",
        status: "WARN",
        details: "Scroll depth analysis completed",
        interaction_filter_key: "scroll",
      },
      "https://example.com/page",
      [],
      "adobe_launch",
      "Mistracked"
    )
    expect(enriched.metadata).toBe("page is https://example.com/page")
  })

  it("Adobe Launch metadata shows page URL for page load rows", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "adobe_page_view",
        scenario_title: "Adobe Analytics Page Load",
        category: "Page Lifecycle",
        status: "FAIL",
        interaction_filter_key: "page_load",
        details: "No Adobe Analytics page view beacon observed after load.",
      },
      "https://xerabankaep.xerago.com/index.html",
      [],
      "launch",
      "Dark Data"
    )
    expect(enriched.metadata).toBe("page is https://xerabankaep.xerago.com/index.html")
  })

  it("click metadata includes surrounding section/context around the CTA", () => {
    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "cdp_launch_text_link",
          interaction_filter_key: "text_link",
          element_metadata: {
            control_label: "Savings Account",
            card_context: "Personal Banking Products",
            placement_id: "hero",
          },
        },
        "Text link click"
      )
    ).toBe("cta is Savings Account section is Personal Banking Products placement is Hero")
  })

  it("form metadata prefers form_name", () => {
    expect(
      buildScopedInteractionMetadataSummary(
        {
          scenario_id: "aep_form_start_1",
          interaction_filter_key: "form",
          element_metadata: {
            form_name: "Open Account",
            control_label: "Form 1",
            section_heading: "Get Started",
          },
        },
        "Form"
      )
    ).toBe("form is Open Account section is Get Started")
  })

  it("Adobe Launch metadata keeps button tag context only", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "cta_interaction_1",
        scenario_title: "Button Click Tracking",
        category: "Interaction Tracking",
        status: "FAIL",
        interaction_filter_key: "button_click",
        element_metadata: {
          control_label: "Subscribe",
          section_heading: "Newsletter",
          placement_id: "footer",
        },
      },
      "https://example.com/",
      [],
      "adobe_launch",
      "Dark Data"
    )
    expect(enriched.metadata).toContain("cta is Subscribe")
    expect(enriched.metadata).toContain("section is Newsletter")
    expect(enriched.metadata).not.toContain("page is")
  })

  it("Adobe Launch metadata includes form tag context", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "form_tracking_analysis",
        scenario_title: "Form Tracking Analysis",
        category: "Form & Engagement Tracking Audit",
        status: "FAIL",
        interaction_filter_key: "form",
        element_metadata: {
          control_label: "Contact Us",
          section_heading: "Get in Touch",
          form_name: "Contact Us",
        },
      },
      "https://example.com/",
      [],
      "adobe_launch",
      "Dark Data"
    )
    expect(enriched.metadata).toBe('form is Contact Us section is Get in Touch')
  })

  it("shows Unclassified when interaction_filter_key is null", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "gtm_cta_tracking_missing",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        interaction_filter_key: null,
      },
      "https://example.com/",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.interactionType).toBe("Unclassified")
  })

  it("resolves interaction type from scenario_id mapping when filter key is absent", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "scroll",
          label: "Scroll Depth",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: { scroll_depth_tracking: "scroll" },
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        category: "Form & Engagement Tracking Audit",
        status: "WARN",
      },
      "https://example.com/page",
      [],
      "gtm",
      "Mistracked"
    )
    expect(enriched.interactionType).toBe("Scroll Depth")
  })

  it("uses filter key label when interaction_filter_key is set", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "scroll",
          label: "Scroll Depth",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        category: "Form & Engagement Tracking Audit",
        status: "WARN",
        interaction_filter_key: "scroll",
      },
      "https://example.com/page",
      [],
      "gtm",
      "Mistracked"
    )
    expect(enriched.interactionType).toBe("Scroll Depth")
  })

  it("prefers runtime final interaction filter key over detected hover key", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "button_click",
          label: "Button click",
          is_active: true,
          sort_order: 0,
        },
        {
          key: "hover",
          label: "Hover",
          is_active: true,
          sort_order: 1,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const row = {
      scenario_id: "cdp_aep_websdk_hover_1",
      category: "Interaction Tracking Audit",
      status: "WARN",
      interaction_filter_key: "hover",
      element_metadata: {
        detected_interaction_filter_key: "hover",
        runtime_interaction_filter_key: "button_click",
        final_interaction_filter_key: "button_click",
        classification_source: "runtime_beacon_override",
      },
    }

    expect(resolveRowInteractionFilterKey(row)).toBe("button_click")
    expect(
      enrichAuditRow(row, "https://example.com/page", [], "aep_websdk", "Mistracked")
        .interactionType
    ).toBe("Button click")
  })

  it("adds runtime classification note when beacon overrides hover", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "button_click",
          label: "Button click",
          is_active: true,
          sort_order: 0,
        },
        {
          key: "hover",
          label: "Hover",
          is_active: true,
          sort_order: 1,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "cdp_aep_websdk_hover_1",
        scenario_title: "Hover - Learn more",
        category: "Interaction Tracking Audit",
        status: "WARN",
        interaction_filter_key: "hover",
        element_metadata: {
          control_label: "Learn more",
          detected_interaction_filter_key: "hover",
          runtime_interaction_filter_key: "button_click",
          final_interaction_filter_key: "button_click",
          classification_source: "runtime_beacon_override",
        },
      },
      "https://example.com/page",
      [],
      "aep_websdk",
      "Mistracked"
    )

    expect(enriched.metadata).toContain("Runtime classification: Button click")
    expect(enriched.metadata).toContain("detected as Hover")
  })

  it("enriches audit row with interaction columns", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "button_click",
          label: "Button click",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "gtm_cta_tracking_missing",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        interaction_filter_key: "button_click",
        details: 'CTA "Get Started" was clicked but no GA4 collect hit was detected',
        evidence: ['Button: <a> "Talk to Us" pos=(0,0) [section="Grow with Confidence"]'],
        expected_contract: {
          interaction_filter_key: "button_click",
          datalayer_event_name: "cta_click",
          expected_datalayer_push: {
            event: "cta_click",
            cta: { text: "Get Started", section: "Grow with Confidence" },
          },
        },
      },
      "https://example.com/",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.interactionType).toBe("Button click")
    expect(enriched.interaction).toBe("cta_click")
    expect(enriched.issueType).toBe("Dark Data")
    expect(enriched.metadata).toBe('cta is Get Started section is Grow with Confidence')
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("Step 1:")
    expect(enriched.technicalFix).toContain("dataLayer.push")
    expect(enriched.technicalFix).toContain("Get Started")
    expect(enriched.technicalFix).toContain("Step 2: Publish the GTM container.")
  })

  it("builds fallback GTM technical fix for Dark Data without Define Goals", () => {
    const { snippet, available } = buildTechnicalFixSnippet(null, {
      isGtm: true,
      interactionType: "Click",
      interactionLabel: "Contact Us",
      details: 'CTA "Contact Us" was clicked but no GA4 collect hit was detected',
    })
    expect(available).toBe(true)
    expect(snippet).toContain('event": "cta_click"')
    expect(snippet).toContain("Contact Us")
    expect(snippet).toContain("Step 3: Validate the implementation in Tag Assistant")
  })

  it("builds fallback Adobe technical fix for Mistracked without Define Goals", () => {
    const { snippet, available } = buildTechnicalFixSnippet(null, {
      isGtm: false,
      interactionType: "Click",
      interactionLabel: "Adobe Analytics Beacons Detection",
    })
    expect(available).toBe(true)
    expect(snippet).toContain("adobeDataLayer.push")
    expect(snippet).toContain('event": "internalcampaignClick"')
    expect(snippet).toContain("Adobe Analytics Beacons Detection")
    expect(snippet).toContain("Step 2: Publish the Launch library")
  })

  it("uses expected_contract for technical fix when prescriptive row has contract", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "click_to_phone_tracking",
        scenario_title: "Click to Phone",
        category: "Button / CTA",
        status: "FAIL",
        interaction_filter_key: "click_phone",
        prescriptive_mode: true,
        gap_code: "missing_tracking",
        expected_contract: {
          interaction_filter_key: "click_phone",
          platform: "adobe_launch",
          datalayer_event_name: "internalcampaignClick",
          expected_datalayer_push: {
            event: "internalcampaignClick",
            internalCampaign: {
              category: "Phone Click",
              ctatext: "Call Us",
              title: "Call Us",
            },
          },
        },
      },
      "https://example.com/",
      [],
      "launch",
      "Dark Data"
    )
    expect(enriched.technicalFix).toContain("internalcampaignClick")
    expect(enriched.technicalFix).toContain("adobeDataLayer.push")
    expect(enriched.technicalFix).toContain("Phone Click")
    expect(enriched.technicalFix).toContain("Call Us")
    expect(enriched.technicalFix).not.toContain("cta_click")
  })

  it("uses AEP expected_contract for alloy sendEvent technical fix", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "hover_animation_tracking",
        scenario_title: "Hover Animation",
        category: "Hover",
        status: "FAIL",
        interaction_filter_key: "hover_animation",
        prescriptive_mode: true,
        gap_code: "missing_tracking",
        expected_contract: {
          interaction_filter_key: "hover_animation",
          platform: "aep_websdk",
          datalayer_event_name: "web.webinteraction.linkClicks",
          datalayer_root: "web.webInteraction",
          expected_datalayer_push: {
            event: "web.webinteraction.linkClicks",
            "web.webInteraction": {
              name: "Animated CTA",
              URL: "https://example.com/cta",
              type: "other",
            },
          },
        },
      },
      "https://example.com/",
      [],
      "aep_websdk",
      "Dark Data"
    )
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain('alloy("sendEvent"')
    expect(enriched.technicalFix).toContain("web.webinteraction.linkClicks")
    expect(enriched.technicalFix).toContain("Animated CTA")
    expect(enriched.technicalFix).toContain("/interact or /ee")
    expect(enriched.technicalFix).not.toContain("adobeDataLayer.push")
  })

  it("shows filter-key technical fix when expected_contract is absent for click interactions", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "click_phone",
          label: "Click to Phone",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "click_to_phone_tracking",
        scenario_title: "Click to Phone",
        category: "Button / CTA",
        status: "FAIL",
        interaction_filter_key: "click_phone",
        details: 'Phone link "Call Us" produced no tracking',
      },
      "https://example.com/",
      [],
      "launch",
      "Dark Data"
    )
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("adobeDataLayer.push")
    expect(enriched.technicalFix).toContain("internalcampaignClick")
    expect(enriched.technicalFix).toContain("Adobe Launch rule")
    expect(enriched.technicalFix).not.toContain("GTM tag")
  })

  it("uses Adobe technical fix when audit type is Adobe even if contract platform is GTM", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "button_click",
        scenario_title: "Button Click",
        category: "Button / CTA",
        status: "FAIL",
        interaction_filter_key: "button_click",
        expected_contract: {
          interaction_filter_key: "button_click",
          platform: "gtm",
          datalayer_event_name: "cta_click",
          expected_datalayer_push: { event: "cta_click" },
        },
      },
      "https://example.com/",
      [],
      "adobe_launch",
      "Dark Data"
    )
    expect(enriched.technicalFix).toContain("adobeDataLayer.push")
    expect(enriched.technicalFix).toContain("Adobe Launch rule")
    expect(enriched.technicalFix).not.toContain("GTM tag")
    expect(enriched.technicalFix).not.toContain("GTM container")
  })

  it("shows technical fix for scroll rows without expected_contract", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "scroll",
          label: "Scroll Depth",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: { scroll_depth_tracking: "scroll" },
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        scenario_title: "Scroll Depth Tracking",
        category: "Form & Engagement Tracking Audit",
        status: "FAIL",
        interaction_filter_key: "scroll",
      },
      "https://example.com/page",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("dataLayer.push")
    expect(enriched.technicalFix).toContain("scroll")
  })

  it("omits technical fix for infrastructure rows without filter key", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "gtm_error_detection",
        scenario_title: "GTM / GA4 Error Detection",
        category: "Error Detection",
        status: "FAIL",
        details: "[seha.ae/] One or more GTM/GA4-related console errors were detected",
      },
      "https://seha.ae/",
      [],
      "gtm",
      "Dark Data"
    )
    // No interaction_filter_key and no contract → no Technical Fix snippet.
    expect(enriched.technicalFixAvailable).toBe(false)
    expect(enriched.technicalFix).toBe("")
  })

  it("shows technical fix for explicit page_load filter key", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "adobe_page_view",
        scenario_title: "Page View",
        category: "Page Lifecycle",
        status: "FAIL",
        interaction_filter_key: "page_load",
        details: "No Adobe Analytics page view beacon observed.",
      },
      "https://example.com/",
      [],
      "launch",
      "Dark Data"
    )
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("adobeDataLayer.push")
    expect(enriched.technicalFix.toLowerCase()).toMatch(/pageload|page_view|page view/i)
  })

  it("shows technical fix for logo_home dark data without contract", () => {
    setAuditInteractionFilters({
      filterKeys: [
        {
          key: "logo_home",
          label: "Logo / Home",
          is_active: true,
          sort_order: 0,
        },
      ],
      scenarioFilterKey: {},
      scenarioFilterKeyPrefix: {},
      linkKindFilterKey: {},
      placementFilterKey: {},
      interactionKindFilterKey: {},
      logoHomeRule: {},
      defaultClickFilterKey: null,
      filterKeyToIssueTypes: {},
    })

    const enriched = enrichAuditRow(
      {
        scenario_id: "cdp_launch_logo_home",
        scenario_title: "Adobe Analytics Logo/Home click",
        category: "Click Interactions",
        status: "FAIL",
        interaction_filter_key: "logo_home",
        details: "Could not exercise control 'Xera Bank — Home'.",
        element_metadata: { control_label: "Xera Bank — Home", text: "Xera Bank — Home" },
      },
      "https://xerabankaep.xerago.com/index.html",
      [],
      "launch",
      "Dark Data"
    )
    expect(enriched.technicalFixAvailable).toBe(true)
    expect(enriched.technicalFix).toContain("adobeDataLayer.push")
  })
})

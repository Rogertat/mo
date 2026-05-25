import {
  deriveInteractionType,
  enrichAuditRow,
  extractGoalMetricsFromProject,
  getAuditDetailDisplay,
  parseInteractionLabel,
  buildClickMetadataSummary,
  buildTechnicalFixSnippet,
  formatTechnicalFixWithDeploymentGuidance,
  findMatchingGoalMetric,
} from "../../lib/audit-interaction-utils"

describe("audit-interaction-utils", () => {
  it("parses CTA label from details", () => {
    expect(
      parseInteractionLabel('CTA "Talk to Us" was clicked but no GA4 collect hit was detected')
    ).toBe("Talk to Us")
  })

  it("uses Scroll Depth Tracking as interaction label (not em dash)", () => {
    expect(parseInteractionLabel("", [], "Scroll Depth Tracking")).toBe("Scroll Depth Tracking")
  })

  it("uses scenario title as fallback interaction label", () => {
    expect(parseInteractionLabel("", [], "Button Click Tracking")).toBe("Button Click Tracking")
  })

  it("enriches scroll scenario row with scenario title as interaction column", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "scroll_depth_tracking",
        scenario_title: "Scroll Depth Tracking",
        category: "Form & Engagement Tracking Audit",
        status: "WARN",
        details:
          "Scroll depth analysis completed; not all 25/50/75/100% milestones were observed in GA4 payloads.",
      },
      "https://example.com/page",
      [],
      "gtm",
      "Mistracked"
    )
    expect(enriched.interactionType).toBe("Scroll")
    expect(enriched.interaction).toBe("Scroll Depth Tracking")
    expect(enriched.metadata).toBe("-")
    expect(enriched.technicalFix).toContain("dataLayer.push")
    expect(enriched.technicalFix).toContain("Include this data layer snippet on the website")
    expect(enriched.technicalFix).toContain("proceed with deployment")
  })

  it("prefixes deployment guidance on technical fix snippets", () => {
    const out = formatTechnicalFixWithDeploymentGuidance('dataLayer.push({ "event": "formLoad" });', true)
    expect(out).toMatch(/Include this data layer snippet on the website/i)
    expect(out).toContain("dataLayer.push")
  })

  it("returns plain-language detail for GA4 page-load scenarios", () => {
    expect(
      getAuditDetailDisplay(
        "ga4_events_without_parameters",
        undefined,
        "[site] Some GA4 events fire without custom event parameters (ep.*)"
      )
    ).toBe("On this page load call, the custom event parameter is missing.")
    expect(
      getAuditDetailDisplay(
        "ga4_multiple_properties",
        undefined,
        "[site] Multiple distinct GA4 measurement IDs detected"
      )
    ).toBe("On this page load, more than one measurement ID is in use.")
    expect(
      getAuditDetailDisplay(
        "ga4_duplicate_events",
        undefined,
        "[site] Some GA4 events are firing more than once per page load."
      )
    ).toBe("On this page load, more than one call is occurring for the same event.")
    expect(getAuditDetailDisplay("ga4_duplicate_events", "Custom UI copy", "legacy")).toBe(
      "Custom UI copy"
    )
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
                          datalayer_path: ["data.link_text", "data.link_url"],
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
    expect(snippet).toContain("proceed with deployment")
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

  it("builds aggregate button_click_tracking metadata from per-CTA evidence", () => {
    const md = buildClickMetadataSummary({
      scenario_id: "button_click_tracking",
      evidence: [
        'CTA: "Talk to Us" | Section: "Grow with Confidence"',
        'CTA: "Explore Business" | Section: "Grow with Confidence"',
      ],
    })
    expect(md).toContain("Grow with Confidence")
    expect(md).toContain("Talk to Us")
  })

  it("enriches audit row with interaction columns", () => {
    const enriched = enrichAuditRow(
      {
        scenario_id: "gtm_cta_tracking_missing",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        details: 'CTA "Get Started" was clicked but no GA4 collect hit was detected',
        evidence: ['Button: <a> "Talk to Us" pos=(0,0) [section="Grow with Confidence"]'],
      },
      "https://example.com/",
      [],
      "gtm",
      "Dark Data"
    )
    expect(enriched.interactionType).toBe("Click")
    expect(enriched.interaction).toBe("Get Started")
    expect(enriched.issueType).toBe("Dark Data")
    expect(enriched.metadata).toContain("Get Started")
    expect(enriched.metadata).toContain('Section: "Grow with Confidence"')
  })
})

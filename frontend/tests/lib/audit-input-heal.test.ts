import {
  healRowMatchesMetricSpec,
  INPUT_HEAL_FILTER_KEYS,
} from "../../lib/audit-heal-scenario-registry"
import type { GoalMetricSpec } from "../../lib/audit-interaction-utils"
import {
  buildFallbackDataLayerFromFilterKey,
  GTM_INPUT_FILTER_KEYS,
} from "../../lib/tracking-contract"

describe("input interactions auto heal", () => {
  it("exposes input filter keys for GTM/Launch change inject", () => {
    expect(GTM_INPUT_FILTER_KEYS.has("text_input")).toBe(true)
    expect(GTM_INPUT_FILTER_KEYS.has("otp_input")).toBe(true)
    expect(INPUT_HEAL_FILTER_KEYS.has("file_upload")).toBe(true)
  })

  it("builds Launch fieldChange fallback without field values", () => {
    const push = buildFallbackDataLayerFromFilterKey("text_input", false, {
      label: "Email",
      href: "",
      scenarioId: "text_input_tracking",
    })
    expect(push).toEqual({
      event: "fieldChange",
      form: { name: "<Field Name>", category: "Input" },
    })
    expect(JSON.stringify(push)).not.toMatch(/value/i)
  })

  it("builds GTM input fallback with form_id / field_name only", () => {
    const push = buildFallbackDataLayerFromFilterKey("checkbox_selection", true, {
      label: "Agree",
      href: "",
      scenarioId: "checkbox_selection_tracking",
    })
    expect(push).toEqual({
      event: "checkbox_selection",
      form_id: "<Field Name>",
      form_name: "<Field Name>",
      field_name: "<Field Name>",
    })
  })

  it("matches Input heal rows to Form metrics with change trigger", () => {
    const metric: GoalMetricSpec = {
      goalName: "Goal",
      kpiCategoryName: "Conversion",
      kpiName: "Form",
      metricId: 11,
      metricName: "Field Change",
      eventName: "fieldChange",
      dimensions: [{ name: "Form Name", datalayerPaths: ["form.name"] }],
      eventPaths: ["form.name"],
      hasPageloadTrigger: false,
      triggerTypes: new Set(["change"]),
    }
    const row = {
      scenario_id: "text_input_tracking",
      interaction_filter_key: "text_input",
      category: "Input Interactions",
    }
    expect(healRowMatchesMetricSpec(metric, row)).toBe(true)
  })
})

import {
  buildProjectDataFromPayload,
  extractGoalMetricsFromProject,
  listHealReadyGoalMetrics,
  resolveGoalsConfiguredFromProjectData,
  resolveProjectGoalsPayload,
  scopeProjectGoalsForHeal,
} from "../../lib/define-goals-contract"
import { setHealInteractionMappings } from "../../lib/heal-interaction-config"
import { defaultHealInteractionMappingsForTests } from "../fixtures/heal-interaction-config.fixture"

beforeAll(() => {
  setHealInteractionMappings(defaultHealInteractionMappingsForTests())
})

const sampleGoalTree = {
  goals: [
    {
      goal_name: "Conversion",
      kpi_categories: [
        {
          kpi_category_name: "Form",
          kpis: [
            {
              kpi_name: "Form KPI",
              metrics: [
                {
                  metric_id: 1,
                  metric_name: "Form Start",
                  events: [
                    {
                      datalayer_event_name: "formStart",
                      datalayer_path: ["form.name"],
                      event_trigger_type: "Focus",
                    },
                  ],
                },
              ],
              dimensions: [
                {
                  dimension_name: "Form name",
                  evars: [{ data_layer_path: ["form.name"] }],
                },
              ],
            },
          ],
        },
      ],
    },
  ],
}

describe("define-goals-contract", () => {
  it("resolves goals from details envelope", () => {
    const resolved = resolveProjectGoalsPayload({
      project_id: 26,
      details: sampleGoalTree,
    })
    expect(resolved.hasGoalsContainer).toBe(true)
    expect(resolved.goals).toHaveLength(1)
  })

  it("resolves goals from top-level goals array", () => {
    const resolved = resolveProjectGoalsPayload(sampleGoalTree)
    expect(resolved.goals).toHaveLength(1)
  })

  it("extracts heal-ready metrics from explicit datalayer fields only", () => {
    const metrics = extractGoalMetricsFromProject({
      details: sampleGoalTree,
    })
    expect(metrics).toHaveLength(1)
    expect(metrics[0]?.eventName).toBe("formStart")
    expect(listHealReadyGoalMetrics(metrics)).toHaveLength(1)
  })

  it("scopes goals by audit scenario rows", () => {
    const payload = { details: sampleGoalTree }
    const projectData = buildProjectDataFromPayload(payload)
    const scoped = scopeProjectGoalsForHeal(projectData, {
      scenarioIds: ["form_tracking_1_formstart"],
      rows: [{ scenario_id: "form_tracking_1_formstart", category: "Form & Engagement Tracking Audit" }],
    })
    const metrics = extractGoalMetricsFromProject(scoped)
    expect(metrics.length).toBeGreaterThan(0)
  })

  it("skips metrics without explicit datalayer_event_name", () => {
    const metrics = extractGoalMetricsFromProject({
      goals: [
        {
          goal_name: "G",
          kpi_categories: [
            {
              kpi_category_name: "C",
              kpis: [
                {
                  kpi_name: "K",
                  metrics: [{ metric_id: 2, metric_name: "Form Start", events: [] }],
                  dimensions: [],
                },
              ],
            },
          ],
        },
      ],
    })
    expect(metrics).toHaveLength(0)
  })

  it("resolveGoalsConfiguredFromProjectData is false when goals exist without datalayer_event_name", () => {
    const payload = {
      goals: [
        {
          goal_name: "Engagement Tracking",
          kpi_categories: [
            {
              kpi_category_name: "CTA",
              kpis: [
                {
                  kpi_name: "Click KPI",
                  metrics: [{ metric_id: 9, metric_name: "Clicks", events: [] }],
                  dimensions: [],
                },
              ],
            },
          ],
        },
      ],
    }
    expect(resolveProjectGoalsPayload(payload).goals).toHaveLength(1)
    expect(resolveGoalsConfiguredFromProjectData(payload)).toBe(false)
  })

  it("resolveGoalsConfiguredFromProjectData is true when at least one metric has datalayer_event_name", () => {
    expect(resolveGoalsConfiguredFromProjectData({ details: sampleGoalTree })).toBe(true)
  })
})

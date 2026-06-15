import {
  collectIssueTypesFromHealContext,
  healSelectionRequiresDataLayerContract,
  scenarioToIssueTypes,
} from "../../lib/audit-heal-scenario-registry"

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
  })
})

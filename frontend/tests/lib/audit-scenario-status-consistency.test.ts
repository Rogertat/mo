import {
  effectiveScenarioStatus,
  passStatusContradictsDetails,
} from "../../lib/audit-scenario-status-consistency"

describe("audit-scenario-status-consistency", () => {
  it("flags contradictory beacon PASS rows", () => {
    expect(
      passStatusContradictsDetails(
        "adobe_analytics_beacons",
        "PASS",
        "No Adobe Analytics beacons found"
      )
    ).toBe(true)
  })

  it("downgrades contradictory PASS to FAIL", () => {
    expect(
      effectiveScenarioStatus(
        "rsid_detection",
        "PASS",
        "No RSID found in beacons"
      )
    ).toBe("FAIL")
  })
})

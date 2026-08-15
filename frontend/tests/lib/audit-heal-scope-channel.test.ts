import { computeHealScopeCoverage } from "../../lib/audit-heal-scope"
import {
  classifyRowHealChannel,
  ENV_CLASSIFY_LABEL,
  healChannelLabel,
} from "../../lib/audit-heal-channel"
import { validateAdobeHealPrerequisites } from "../../lib/audit-adobe-heal-validation"

describe("computeHealScopeCoverage", () => {
  it("warns when fewer than half of healable issues are selected", () => {
    const result = computeHealScopeCoverage(4, 23)
    expect(result.isPartialSelection).toBe(true)
    expect(result.shouldWarnScope).toBe(true)
    expect(result.warningMessage).toContain("4 of 23")
  })

  it("does not warn when all healable issues are selected", () => {
    const result = computeHealScopeCoverage(10, 10)
    expect(result.isPartialSelection).toBe(false)
    expect(result.shouldWarnScope).toBe(false)
    expect(result.warningMessage).toBeNull()
  })
})

describe("classifyRowHealChannel", () => {
  it("marks missing datalayer rows as CMS fix", () => {
    const channel = classifyRowHealChannel(
      {
        scenario_id: "form_tracking_1_formStart",
        gap_code: "missing_datalayer",
        status: "FAIL",
      },
      { tagPresent: true, siteDlPresent: false }
    )
    expect(healChannelLabel(channel)).toBe("CMS fix")
  })

  it("marks tag-missing interaction rows as Embed fix", () => {
    const channel = classifyRowHealChannel(
      {
        scenario_id: "form_tracking_1_formStart",
        gap_code: "missing_tracking",
        status: "FAIL",
      },
      { tagPresent: false, siteDlPresent: false }
    )
    expect(healChannelLabel(channel)).toBe("Embed fix")
  })

  it("marks mistracked rows with data layer as Launch heal", () => {
    const channel = classifyRowHealChannel(
      {
        scenario_id: "button_tracking_1",
        gap_code: "missing_tracking",
        observed_contract: {
          datalayer_pushes: [{ event: "internalcampaignClick" }],
          beacons: [],
        },
        status: "FAIL",
      },
      { tagPresent: true, siteDlPresent: true }
    )
    expect(healChannelLabel(channel)).toBe("Launch heal")
  })
})

describe("ENV_CLASSIFY_LABEL", () => {
  it("is hardcoded false so classify labels stay hidden in the UI", () => {
    // Flip to true in audit-heal-channel.ts to show CMS/Embed/Launch labels.
    expect(ENV_CLASSIFY_LABEL).toBe(false)
  })
})

describe("validateAdobeHealPrerequisites heal scope", () => {
  it("partitions blockers and returns heal scope metadata", () => {
    const result = validateAdobeHealPrerequisites({
      healUrl: "https://example.com/products",
      rows: [{ scenario_id: "page404_error_tagging", category: "Error Detection", status: "FAIL" }],
      scenarioIds: ["page404_error_tagging"],
      urlGroups: [
        {
          url: "https://example.com/products",
          allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
        },
      ],
      goalMetrics: [],
      goalsLoaded: true,
      goalsConfigured: false,
      goalsAutoSelectable: false,
      healScopeSelectedCount: 4,
      healScopeEligibleTotal: 23,
    })

    expect(result.launchBlockers.some((b) => b.id === "data_layer_values_missing")).toBe(true)
    expect(result.healScope?.selectedCount).toBe(4)
    expect(result.healScope?.shouldWarnScope).toBe(true)
  })
})

import { describe, expect, it } from "vitest"
import {
  extractSiteTrackingSignals,
  hasDlPushes,
  hasSsBeacon,
  healPossibilityBadgeClass,
  HEAL_POSSIBILITY_LABELS,
  resolveHealPossibilityLabel,
  resolveRowTrackingSignals,
} from "@/lib/audit-heal-possibility"

describe("audit-heal-possibility", () => {
  it("detects interaction-level DL pushes and /b/ss/ beacons", () => {
    expect(
      hasDlPushes({
        datalayer_pushes: [{ event: "ctaClick" }],
      })
    ).toBe(true)
    expect(
      hasSsBeacon({
        beacons: [{ url: "https://example.com/b/ss/rsid/1/", kind: "INTERACTION" }],
      })
    ).toBe(true)
  })

  it("reads site launch and DL signals from url group infrastructure rows", () => {
    const siteSignals = extractSiteTrackingSignals({
      allCategories: [
        {
          iterations: [
            { scenario_id: "adobe_launch", status: "PASS" },
            { scenario_id: "adobe_analytics_beacons", status: "PASS" },
          ],
        },
      ],
    })
    expect(siteSignals.tagPresent).toBe(true)
    expect(siteSignals.siteDlPresent).toBe(true)
  })

  it("maps missing_tracking + launch present + no interaction beacon to mistracked full heal", () => {
    const siteSignals = extractSiteTrackingSignals({
      allCategories: [{ iterations: [{ scenario_id: "adobe_launch", status: "PASS" }] }],
    })
    const signals = resolveRowTrackingSignals(
      { beacons: [], datalayer_pushes: [] },
      { ...siteSignals, siteDlPresent: true }
    )
    expect(signals).toMatchObject({
      dlPresent: true,
      tagPresent: true,
      beaconPresent: false,
    })

    const result = resolveHealPossibilityLabel({
      status: "FAIL",
      gap_code: "missing_tracking",
      observed_contract: { beacons: [], datalayer_pushes: [] },
      siteSignals: { tagPresent: true, siteDlPresent: true },
    })
    expect(result).toEqual({
      label: "Heal Mistracked",
      confidence: "full",
    })
  })

  it("maps missing_tracking without launch to dark data heal", () => {
    const result = resolveHealPossibilityLabel({
      status: "FAIL",
      gap_code: "missing_tracking",
      observed_contract: { beacons: [], datalayer_pushes: [] },
      siteSignals: { tagPresent: false, siteDlPresent: true },
    })
    expect(result.label).toBe("Heal Dark")
    expect(result.confidence).toBe("full")
  })

  it("maps missing_tracking with neither DL nor tag to partial dark data heal", () => {
    const result = resolveHealPossibilityLabel({
      status: "FAIL",
      gap_code: "missing_tracking",
      observed_contract: { beacons: [], datalayer_pushes: [] },
      siteSignals: { tagPresent: false, siteDlPresent: false },
    })
    expect(result).toEqual({
      label: "Partial Dark",
      confidence: "partial",
    })
  })

  it("maps missing_datalayer with tag present to partial mistracked heal", () => {
    const result = resolveHealPossibilityLabel({
      status: "FAIL",
      gap_code: "missing_datalayer",
      observed_contract: {
        beacons: [{ url: "https://example.com/b/ss/rsid/1/", kind: "PAGE_VIEW" }],
        datalayer_pushes: [],
      },
      siteSignals: { tagPresent: true, siteDlPresent: false },
    })
    expect(result).toEqual({
      label: "Partial Mistracked",
      confidence: "partial",
    })
  })

  it("maps missing_datalayer without tag to partial dark data heal", () => {
    const result = resolveHealPossibilityLabel({
      status: "FAIL",
      gap_code: "missing_datalayer",
      observed_contract: {
        beacons: [{ url: "https://example.com/b/ss/rsid/1/", kind: "PAGE_VIEW" }],
        datalayer_pushes: [],
      },
      siteSignals: { tagPresent: false, siteDlPresent: true },
    })
    expect(result).toEqual({
      label: "Partial Dark",
      confidence: "partial",
    })
  })

  it("maps heal possibility badge colors: mistracked amber, others red", () => {
    expect(healPossibilityBadgeClass(HEAL_POSSIBILITY_LABELS.healMistracked)).toContain("amber")
    expect(healPossibilityBadgeClass(HEAL_POSSIBILITY_LABELS.healDark)).toContain("red")
    expect(healPossibilityBadgeClass(HEAL_POSSIBILITY_LABELS.partialDark)).toContain("red")
    expect(healPossibilityBadgeClass(HEAL_POSSIBILITY_LABELS.partialMistracked)).toContain("red")
  })

  it("returns no subtitle for PASS and no_blueprint rows", () => {
    expect(
      resolveHealPossibilityLabel({
        status: "PASS",
        gap_code: null,
        siteSignals: { tagPresent: true, siteDlPresent: true },
      }).label
    ).toBeNull()
    expect(
      resolveHealPossibilityLabel({
        status: "FAIL",
        gap_code: "no_blueprint",
        siteSignals: { tagPresent: false, siteDlPresent: false },
      }).label
    ).toBeNull()
  })
})

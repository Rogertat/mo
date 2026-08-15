import { describe, expect, it } from "vitest"
import {
  extractSiteTrackingSignals,
  hasDlPushes,
  hasSsBeacon,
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

  it("does not treat missing adobe_launch row as Embed (interaction-scoped audits)", () => {
    const siteSignals = extractSiteTrackingSignals({
      allCategories: [
        {
          iterations: [
            {
              scenario_id: "button_click_tracking",
              status: "FAIL",
              gap_code: "missing_tracking",
              observed_contract: { beacons: [], datalayer_pushes: [] },
            },
          ],
        },
      ],
    })
    expect(siteSignals.tagPresent).toBe(true)
  })

  it("marks tagPresent false only when adobe_launch explicitly failed", () => {
    const siteSignals = extractSiteTrackingSignals({
      allCategories: [
        {
          iterations: [{ scenario_id: "adobe_launch", status: "FAIL" }],
        },
      ],
    })
    expect(siteSignals.tagPresent).toBe(false)
  })

  it("treats AA beacon PASS as tag present when launch scenario failed", () => {
    const siteSignals = extractSiteTrackingSignals({
      allCategories: [
        {
          iterations: [
            { scenario_id: "adobe_launch", status: "FAIL" },
            { scenario_id: "adobe_analytics_beacons", status: "PASS" },
          ],
        },
      ],
    })
    expect(siteSignals.tagPresent).toBe(true)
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
    expect(
      resolveHealPossibilityLabel({
        status: "WARN",
        gap_code: "interaction_not_on_page",
        siteSignals: { tagPresent: true, siteDlPresent: true },
      }).label
    ).toBeNull()
  })
})

import {
  buildGtmHealVerificationResults,
  buildGtmVerificationBanner,
} from "../../lib/audit-gtm-heal-verify"

describe("audit-gtm-heal-verify", () => {
  const storageKey =
    "https://example.com/::Interaction Tracking Audit::page_view::0"

  it("maps overall VERIFIED proof to verified heal status", () => {
    const results = buildGtmHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "page_view",
          status: "FAIL",
          url: "https://example.com/",
          category: "Interaction Tracking Audit",
        },
      },
      proof: {
        status: "passed",
        verification_status: "VERIFIED",
        reason: "g_collect_and_datalayer_ok",
        evidence: {
          expected_events: ["page_view"],
          missing_expected_events: [],
          observed_events: ["page_view"],
        },
      },
    })
    expect(results[storageKey]?.verificationStatus).toBe("verified")
    expect(results[storageKey]?.afterStatus).toBe("PASS")
  })

  it("maps failed proof to failed heal status", () => {
    const results = buildGtmHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "page_view",
          status: "FAIL",
          url: "https://example.com/",
        },
      },
      proof: {
        status: "failed",
        verification_status: "FAILED",
        reason: "gtm_or_ga4_not_detected",
      },
    })
    expect(results[storageKey]?.verificationStatus).toBe("failed")
    expect(results[storageKey]?.afterStatus).toBe("FAIL")
  })

  it("maps skipped proof-disabled responses to published_unverified", () => {
    const results = buildGtmHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "page_view",
          status: "FAIL",
          url: "https://example.com/",
        },
      },
      proof: {
        status: "skipped",
        verification_status: "PUBLISHED_UNVERIFIED",
        reason: "gtm_heal_proof_disabled",
      },
    })
    expect(results[storageKey]?.verificationStatus).toBe("published_unverified")
    expect(results[storageKey]?.proofErrors).toBeUndefined()
  })

  it("builds passed / failed banners from statuses", () => {
    expect(
      buildGtmVerificationBanner({
        verificationStatuses: ["verified", "verified"],
      })
    ).toEqual({
      kind: "passed",
      message: "Verification passed for 2 interactions.",
    })
    expect(
      buildGtmVerificationBanner({
        verificationStatuses: ["failed", "failed"],
      })?.kind
    ).toBe("failed")
    expect(
      buildGtmVerificationBanner({
        verificationStatuses: ["verified", "failed"],
      })?.kind
    ).toBe("mixed")
  })
})

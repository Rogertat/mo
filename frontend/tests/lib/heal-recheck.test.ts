import {
  formatRecheckSummary,
  mapCanonicalVerificationStatus,
  recheckMethodLabel,
  recheckStatusLabel,
  resolveCompletionVerificationStatus,
} from "@/lib/heal-recheck"

describe("heal-recheck", () => {
  it("labels presence-only re-check distinctly", () => {
    expect(recheckMethodLabel("presence_scan")).toBe("Presence-only re-check")
    expect(
      formatRecheckSummary({
        deploy_request_id: 1,
        status: "passed",
        recheck_method: "presence_scan",
        presence_label: "Platform tag detected (presence-only re-check)",
        summary: "[Presence-only] adobe tagging detected on the page",
      })
    ).toContain("presence-only")
  })

  it("surfaces regression on interaction proof re-check", () => {
    const label = recheckStatusLabel({
      deploy_request_id: 1,
      status: "failed",
      recheck_method: "interaction_proof",
      verification_status: "PROOF_FAILED",
      regression_detected: true,
    })
    expect(label).toBe("Regression detected")
  })

  it("maps canonical verification statuses for UI merge", () => {
    expect(mapCanonicalVerificationStatus("VERIFIED")).toBe("verified")
    expect(mapCanonicalVerificationStatus("PROOF_FAILED")).toBe("failed")
    expect(mapCanonicalVerificationStatus("PROOF_INCONCLUSIVE")).toBe("inconclusive")
    expect(mapCanonicalVerificationStatus("LOW_CONFIDENCE")).toBe("inconclusive")
    expect(mapCanonicalVerificationStatus("partial")).toBe("partial")
  })

  it("resolves completion_details proof.status passed to verified", () => {
    expect(
      resolveCompletionVerificationStatus({
        verification_status: "VERIFYING",
        proof: { status: "passed" },
      })
    ).toBe("verified")
  })
})

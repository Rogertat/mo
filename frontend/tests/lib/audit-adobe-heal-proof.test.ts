import {
  buildHealRowsForRuntimeProof,
  combineVerificationWithProofStatus,
  mergeAnalyticsProofIntoVerificationResults,
} from "../../lib/audit-adobe-heal-proof"
import type { HealVerificationResult } from "../../lib/audit-heal-records"

describe("audit-adobe-heal-proof", () => {
  it("builds heal rows with storage keys from before snapshots", () => {
    const rows = buildHealRowsForRuntimeProof({
      "https://example.com/apply::Form::form_tracking_1_formStart::0": {
        scenarioId: "form_tracking_1_formStart",
        status: "FAIL",
        url: "https://example.com/apply",
        category: "Form",
      },
    })
    expect(rows).toEqual([
      {
        storage_key: "https://example.com/apply::Form::form_tracking_1_formStart::0",
        source_url: "https://example.com/apply",
        scenario_id: "form_tracking_1_formStart",
        category: "Form",
      },
    ])
  })

  it("prefers stricter proof status over audit-only verified", () => {
    expect(combineVerificationWithProofStatus("verified", "failed")).toBe("failed")
    expect(combineVerificationWithProofStatus("verified", "partial")).toBe("partial")
    expect(combineVerificationWithProofStatus("verified", "verified")).toBe("verified")
  })

  it("merges runtime proof layers into verification results", () => {
    const auditResults: Record<string, HealVerificationResult> = {
      key1: {
        scenarioId: "form_tracking_1_formStart",
        url: "https://example.com/apply",
        beforeStatus: "FAIL",
        afterStatus: "PASS",
        verificationStatus: "verified",
      },
    }
    const merged = mergeAnalyticsProofIntoVerificationResults(auditResults, {
      key1: {
        proof_status: "failed",
        layers: {
          data_layer_runtime: true,
          network_beacon: false,
          payload_mapping: false,
        },
        errors: ["No Adobe Analytics /b/ss/ beacon observed after interaction"],
      },
    })
    expect(merged.key1?.verificationStatus).toBe("failed")
    expect(merged.key1?.analyticsProof?.network_beacon).toBe(false)
    expect(merged.key1?.proofErrors?.[0]).toContain("/b/ss/")
  })
})

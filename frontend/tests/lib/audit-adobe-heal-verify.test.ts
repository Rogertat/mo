import {
  applyAdobeHealVerificationToAuditView,
  buildBeforeSnapshotsFromHealRows,
  buildHealVerificationResults,
  deriveVerificationStatus,
  findScenarioStatusOnUrl,
  urlsFromHealRowKeys,
} from "../../lib/audit-adobe-heal-verify"

describe("audit-adobe-heal-verify", () => {
  it("derives verified when FAIL becomes PASS", () => {
    expect(deriveVerificationStatus("FAIL", "PASS")).toBe("verified")
    expect(deriveVerificationStatus("WARN", "PASS")).toBe("verified")
  })

  it("derives failed when FAIL stays FAIL", () => {
    expect(deriveVerificationStatus("FAIL", "FAIL")).toBe("failed")
  })

  it("extracts urls from heal row keys", () => {
    expect(
      urlsFromHealRowKeys([
        "https://example.com/apply::Form & Engagement Tracking Audit::form_tracking_1_formStart::0",
      ])
    ).toEqual(["https://example.com/apply"])
  })

  it("builds before snapshots from heal rows", () => {
    const snapshots = buildBeforeSnapshotsFromHealRows({
      healUrl: "https://example.com/apply",
      rowKeys: [
        "https://example.com/apply::Form & Engagement Tracking Audit::form_tracking_1_formStart::0",
      ],
      rows: [{ scenario_id: "form_tracking_1_formStart", status: "FAIL" }],
    })
    expect(snapshots).toEqual({
      "https://example.com/apply::Form & Engagement Tracking Audit::form_tracking_1_formStart::0": {
        scenarioId: "form_tracking_1_formStart",
        status: "FAIL",
        url: "https://example.com/apply",
      },
    })
  })

  it("compares scenario status after re-audit", () => {
    const results = buildHealVerificationResults({
      beforeSnapshots: {
        "https://example.com/apply::Form::form_tracking_1_formStart::0": {
          scenarioId: "form_tracking_1_formStart",
          status: "FAIL",
          url: "https://example.com/apply",
        },
      },
      scenarios: [
        {
          id: 1,
          scenario_id: "form_tracking_1_formStart",
          scenario_title: "Form start",
          status: "PASS",
          source_url: "https://example.com/apply",
          evidence: [],
          details: "",
          recommendation: "",
        },
      ],
      afterHealthScore: 71,
    })
    const key = "https://example.com/apply::Form::form_tracking_1_formStart::0"
    expect(results[key]?.verificationStatus).toBe("verified")
    expect(results[key]?.afterStatus).toBe("PASS")
    expect(findScenarioStatusOnUrl(
      [
        {
          id: 1,
          scenario_id: "form_tracking_1_formStart",
          scenario_title: "Form start",
          status: "PASS",
          source_url: "https://example.com/apply",
          evidence: [],
          details: "",
          recommendation: "",
        },
      ],
      "https://example.com/apply",
      "form_tracking_1_formStart"
    )).toBe("PASS")
  })

  it("patches audit view with post-heal score and scenario status", () => {
    const patched = applyAdobeHealVerificationToAuditView({
      audit: {
        id: 1,
        audit_session_id: "s1",
        url: "https://example.com",
        overall_status: "COMPLETED",
        health_score: 52,
        total_scenarios: 1,
        passed_scenarios: 0,
        failed_scenarios: 1,
        warning_scenarios: 0,
        created_date: "2026-06-12",
        recommendations: [],
      },
      scenarios: [
        {
          id: 1,
          scenario_id: "form_tracking_1_formStart",
          scenario_title: "Form start",
          status: "FAIL",
          source_url: "https://example.com/apply",
          evidence: [],
          details: "",
          recommendation: "",
        },
      ],
      rowResults: {
        key: {
          scenarioId: "form_tracking_1_formStart",
          url: "https://example.com/apply",
          beforeStatus: "FAIL",
          afterStatus: "PASS",
          verificationStatus: "verified",
        },
      },
      afterHealthScore: 71,
      afterCategoryScores: {
        "Form & Engagement Tracking Audit": 58,
      },
    })

    expect(patched.audit.health_score).toBe(71)
    expect(patched.scenarios[0]?.status).toBe("PASS")
    expect(
      patched.audit.evidence_summary?.category_scores?.[
        "Form & Engagement Tracking Audit"
      ]
    ).toBe(58)
  })
})

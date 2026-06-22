import {
  applyAdobeHealVerificationToAuditView,
  buildBeforeSnapshotsFromHealRows,
  buildHealVerificationResults,
  deriveVerificationStatus,
  enrichHealVerificationWithImpact,
  findScenarioStatusOnUrl,
  isHealVerificationSuccessful,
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
    })
    const key = "https://example.com/apply::Form::form_tracking_1_formStart::0"
    expect(results[key]?.verificationStatus).toBe("verified")
    expect(results[key]?.afterStatus).toBe("PASS")
    expect(results[key]?.beforeHealthScore).toBeUndefined()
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

  it("enriches verification results with patched audit impact scores", () => {
    const results = buildHealVerificationResults({
      beforeSnapshots: {
        key: {
          scenarioId: "form_tracking_1_formStart",
          status: "FAIL",
          url: "https://example.com/apply",
          category: "Form & Engagement Tracking Audit",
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
    })
    const enriched = enrichHealVerificationWithImpact(results, {
      beforeHealthScore: 52,
      afterHealthScore: 71,
      scoreDelta: 19,
      beforeCategoryScores: { "Form & Engagement Tracking Audit": 40 },
      afterCategoryScores: { "Form & Engagement Tracking Audit": 58 },
    })
    expect(enriched.key?.beforeHealthScore).toBe(52)
    expect(enriched.key?.afterHealthScore).toBe(71)
    expect(enriched.key?.scoreDelta).toBe(19)
  })

  it("patches audit view only for verified rows", () => {
    const patched = applyAdobeHealVerificationToAuditView({
      audit: {
        id: 1,
        audit_session_id: "s1",
        url: "https://example.com",
        overall_status: "COMPLETED",
        health_score: 52,
        total_scenarios: 2,
        passed_scenarios: 0,
        failed_scenarios: 2,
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
        {
          id: 2,
          scenario_id: "button_click_tracking",
          scenario_title: "Button click",
          status: "FAIL",
          source_url: "https://example.com/apply",
          evidence: [],
          details: "",
          recommendation: "",
        },
      ],
      rowResults: {
        verified: {
          scenarioId: "form_tracking_1_formStart",
          url: "https://example.com/apply",
          beforeStatus: "FAIL",
          afterStatus: "PASS",
          verificationStatus: "verified",
        },
        failed: {
          scenarioId: "button_click_tracking",
          url: "https://example.com/apply",
          beforeStatus: "FAIL",
          afterStatus: "FAIL",
          verificationStatus: "failed",
        },
      },
      afterHealthScore: 71,
      afterCategoryScores: {
        "Form & Engagement Tracking Audit": 58,
      },
    })

    expect(patched.audit.health_score).toBe(71)
    expect(patched.scenarios[0]?.status).toBe("PASS")
    expect(patched.scenarios[1]?.status).toBe("FAIL")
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

  it("rejects contradictory PASS beacon verification", () => {
    const results = buildHealVerificationResults({
      beforeSnapshots: {
        key: {
          scenarioId: "adobe_analytics_beacons",
          status: "FAIL",
          url: "https://xerabank.xerago.com/",
        },
      },
      scenarios: [
        {
          id: 1,
          scenario_id: "adobe_analytics_beacons",
          scenario_title: "Adobe Analytics Beacons Detection",
          status: "PASS",
          source_url: "https://xerabank.xerago.com/",
          evidence: [],
          details: "No Adobe Analytics beacons found",
          recommendation: "Implement Adobe Analytics beacon tracking",
        },
      ],
    })
    expect(results.key?.afterStatus).toBe("FAIL")
    expect(results.key?.verificationStatus).toBe("failed")
    expect(results.key?.afterDetails).toBe("No Adobe Analytics beacons found")
  })

  it("treats partial Adobe-only heal as successful when re-audit passed", () => {
    expect(
      isHealVerificationSuccessful({
        scenarioId: "cta_interaction_1",
        url: "https://xerabank.xerago.com/",
        beforeStatus: "FAIL",
        afterStatus: "PASS",
        verificationStatus: "partial",
        analyticsProof: {
          network_beacon: true,
          data_layer_runtime: false,
        },
      })
    ).toBe(true)
  })

  it("patches audit view for partial Adobe-only heal rows", () => {
    const patched = applyAdobeHealVerificationToAuditView({
      audit: {
        id: 586,
        audit_session_id: "s1",
        url: "https://xerabank.xerago.com/",
        overall_status: "COMPLETED",
        health_score: 50,
        total_scenarios: 1,
        passed_scenarios: 0,
        failed_scenarios: 1,
        warning_scenarios: 0,
        created_date: "2026-06-21",
        recommendations: [],
      },
      scenarios: [
        {
          id: 1,
          scenario_id: "cta_interaction_1",
          scenario_title: "Button Click - Interaction 1",
          status: "FAIL",
          source_url: "https://xerabank.xerago.com/",
          evidence: [],
          details: "No s.tl() link tracking call fired",
          recommendation: "",
        },
      ],
      rowResults: {
        key: {
          scenarioId: "cta_interaction_1",
          url: "https://xerabank.xerago.com/",
          beforeStatus: "FAIL",
          afterStatus: "PASS",
          verificationStatus: "partial",
          analyticsProof: {
            network_beacon: true,
            data_layer_runtime: false,
          },
        },
      },
    })

    expect(patched.scenarios[0]?.status).toBe("PASS")
  })

  it("patches audit view with verification details", () => {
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
          scenario_id: "adobe_launch",
          scenario_title: "Adobe Launch",
          status: "FAIL",
          source_url: "https://example.com/",
          evidence: [],
          details: "No Adobe Launch container found",
          recommendation: "Implement Adobe Launch container",
        },
      ],
      rowResults: {
        key: {
          scenarioId: "adobe_launch",
          url: "https://example.com/",
          beforeStatus: "FAIL",
          afterStatus: "PASS",
          verificationStatus: "verified",
          afterDetails: "Adobe Launch container detected via _satellite",
          afterRecommendation: "Adobe Launch container is properly configured",
        },
      },
    })

    expect(patched.scenarios[0]?.status).toBe("PASS")
    expect(patched.scenarios[0]?.details).toBe(
      "Adobe Launch container detected via _satellite"
    )
    expect(patched.scenarios[0]?.recommendation).toBe(
      "Adobe Launch container is properly configured"
    )
  })
})

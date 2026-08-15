import {
  computeCategoryScoreDelta,
  computeHealthScoreDelta,
  extractCategoryScoresFromAudit,
  formatCategoryScoreDeltaLine,
  formatHealthScoreDeltaLine,
  normalizeCategoryScoreMap,
} from "../../lib/audit-heal-score-delta"
import type { AnalyticsPresenceAudit } from "../../lib/audit-api"

describe("audit-heal-score-delta", () => {
  it("formats overall health score delta", () => {
    expect(formatHealthScoreDeltaLine(52, 71)).toBe("Health score 52 → 71 (+19)")
  })

  it("computes signed delta", () => {
    expect(computeHealthScoreDelta(52, 71)).toEqual({
      before: 52,
      after: 71,
      delta: 19,
    })
  })

  it("normalizes category breakdown scores", () => {
    const scores = normalizeCategoryScoreMap({
      "Form & Engagement Tracking Audit": {
        score_percentage: 42.5,
        score: 0.425,
      },
    })
    expect(scores["Form & Engagement Tracking Audit"]).toBe(43)
  })

  it("extracts category scores from audit payload", () => {
    const scores = extractCategoryScoresFromAudit({
      id: 1,
      audit_session_id: "s1",
      url: "https://example.com",
      overall_status: "COMPLETED",
      health_score: 71,
      total_scenarios: 1,
      passed_scenarios: 1,
      failed_scenarios: 0,
      warning_scenarios: 0,
      created_date: "2026-06-12",
      recommendations: [],
      evidence_summary: {
        total_pages_scanned: 1,
        scanning_time: "0s",
        total_issues_found: 0,
        tags_detected: 0,
        active_tags: 0,
        failed_tags: 0,
        coverage_rate: 0,
        data_quality: 0,
        tag_load_speed: 0,
        error_rate: 0,
        category_scores: {
          "Form & Engagement Tracking Audit": 55,
        },
      },
    } satisfies AnalyticsPresenceAudit)
    expect(scores["Form & Engagement Tracking Audit"]).toBe(55)
  })

  it("formats category score delta line", () => {
    const delta = computeCategoryScoreDelta(
      "Form & Engagement Tracking Audit",
      { "Form & Engagement Tracking Audit": 40 },
      { "Form & Engagement Tracking Audit": 58 }
    )
    expect(formatCategoryScoreDeltaLine(delta)).toBe(
      "Form & Engagement Tracking 40 → 58 (+18)"
    )
  })
})

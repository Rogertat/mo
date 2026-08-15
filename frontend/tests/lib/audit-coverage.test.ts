import { describe, expect, test } from "@jest/globals"

import {
  coverageCompletionLabel,
  coverageReasonGroups,
  coverageStatusChips,
  getAuditCoverageSummary,
} from "@/lib/audit-coverage"

describe("audit-coverage", () => {
  test("prefers evidence_summary coverage", () => {
    const summary = getAuditCoverageSummary({
      evidence_summary: {
        coverage_summary: {
          completeness_status: "partial",
          urls_declared: 5,
        },
      },
      technical_details: {
        coverage_summary: {
          completeness_status: "complete",
        },
      },
    } as any)

    expect(summary?.completeness_status).toBe("partial")
    expect(summary?.urls_declared).toBe(5)
  })

  test("returns recommended completion labels", () => {
    expect(coverageCompletionLabel("complete")).toBe("Scan complete")
    expect(coverageCompletionLabel("failed")).toBe("Scan could not be completed")
    expect(coverageCompletionLabel("partial")).toBe("Scan completed with gaps")
  })

  test("parses backward-compatible checked aliases", () => {
    const summary = getAuditCoverageSummary({
      evidence_summary: {
        coverage_summary: {
          urls_checked: 4,
          interactions_checked: 9,
        },
      },
    } as any)

    expect(summary?.urls_completed).toBe(4)
    expect(summary?.interactions_terminal).toBe(9)
  })

  test("groups primary status chips", () => {
    const chips = coverageStatusChips({
      urls_declared: 10,
      urls_completed: 8,
      urls_failed: 1,
      interactions_skipped: 3,
      interaction_failures: 2,
      journeys_total: 1,
      journeys_terminal: 1,
    })

    expect(chips[0]).toEqual({ label: "Checked", value: "8/10 pages" })
    expect(chips[2]).toEqual({ label: "Could not check", value: "1 pages" })
    expect(chips[3]).toEqual({ label: "Not checked for safety", value: "3 interactions" })
  })

  test("groups skipped reasons from audit details", () => {
    const groups = coverageReasonGroups({
      evidence_summary: {
        coverage_summary: {
          interactions_skipped: 2,
          urls_skipped: 1,
        },
      },
      technical_details: {
        failed_url_details: [
          { error: "navigation_timeout" },
          { error: "navigation_timeout" },
          { error: "blocked_by_authentication" },
        ],
      },
    } as any)

    expect(groups).toEqual(
      expect.arrayContaining([
        { label: "navigation_timeout", count: 2 },
        { label: "blocked_by_authentication", count: 1 },
        { label: "Not checked for safety", count: 2 },
        { label: "Not checked by coverage limits", count: 1 },
      ])
    )
  })
})

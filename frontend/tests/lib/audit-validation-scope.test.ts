import { describe, expect, it } from "vitest"
import {
  PAGE_LOAD_INTERACTION_KEY,
  resolveShowInfrastructureIssues,
  buildAuditValidationSummary,
} from "@/lib/audit-validation-scope"

describe("audit-validation-scope", () => {
  it("hides infrastructure when page_load is not in scope", () => {
    expect(resolveShowInfrastructureIssues(["cta", "form"], true)).toBe(false)
    expect(resolveShowInfrastructureIssues(["cta", "form"], false)).toBe(false)
  })

  it("shows infrastructure only when page_load is scoped and toggle is on", () => {
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], true)).toBe(true)
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], false)).toBe(false)
  })

  it("builds validation summary with platform, interactions, and depth", () => {
    const summary = buildAuditValidationSummary(
      "gtm",
      ["cta", PAGE_LOAD_INTERACTION_KEY],
      "Quick (10 pages)",
      [
        { key: "cta", label: "CTA Click" } as never,
        { key: "page_load", label: "Page Load" } as never,
      ],
      true
    )
    expect(summary.platformLabel).toBe("Google Tag Manager (GTM)")
    expect(summary.depthLabel).toBe("Quick (10 pages)")
    expect(summary.interactionLabels).toEqual(["CTA Click", "Page Load"])
    expect(summary.includesPageLoad).toBe(true)
    expect(summary.showPageLoadInfrastructure).toBe(true)
    expect(summary.validatesPlatform).toBe(true)
    expect(summary.validatesDepth).toBe(true)
  })
})

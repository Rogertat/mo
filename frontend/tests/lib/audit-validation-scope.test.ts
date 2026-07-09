import {
  INFRASTRUCTURE_ENGINE_GATE,
  resolveShowInfrastructureIssues,
  buildAuditValidationSummary,
  scopeIncludesInfrastructureInteraction,
  scopeIsExclusivelyInfrastructure,
} from "@/lib/audit-validation-scope"

const filterOptions = [
  { key: "cta", label: "CTA Click", engine_gate: "cta_tracking", is_active: true, sort_order: 0 },
  {
    key: "page_load",
    label: "Page Load",
    engine_gate: INFRASTRUCTURE_ENGINE_GATE,
    is_active: true,
    sort_order: 0,
  },
] as const

describe("audit-validation-scope", () => {
  it("hides infrastructure when no infrastructure interaction is in scope", () => {
    expect(resolveShowInfrastructureIssues(["cta", "form"], true, [...filterOptions])).toBe(false)
    expect(resolveShowInfrastructureIssues(["cta", "form"], false, [...filterOptions])).toBe(false)
  })

  it("shows infrastructure only when an infrastructure interaction is scoped and toggle is on", () => {
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], true, [...filterOptions])).toBe(
      true
    )
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], false, [...filterOptions])).toBe(
      false
    )
  })

  it("always shows infrastructure when scope is exclusively page load", () => {
    expect(scopeIsExclusivelyInfrastructure(["page_load"], [])).toBe(true)
    expect(resolveShowInfrastructureIssues(["page_load"], false, [])).toBe(true)
    expect(resolveShowInfrastructureIssues(["page_load"], false, [...filterOptions])).toBe(true)
  })

  it("shows infrastructure in mixed-scope audits only when user opts in", () => {
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], true, [...filterOptions])).toBe(
      true
    )
    expect(resolveShowInfrastructureIssues(["page_load", "cta"], false, [...filterOptions])).toBe(
      false
    )
  })

  it("builds validation summary with platform, interactions, and depth", () => {
    const summary = buildAuditValidationSummary(
      "gtm",
      ["cta", "page_load"],
      "Quick (10 pages)",
      [...filterOptions],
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

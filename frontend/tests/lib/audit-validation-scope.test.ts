import {
  INFRASTRUCTURE_ENGINE_GATE,
  resolveShowInfrastructureIssues,
  buildAuditValidationSummary,
  scopeIncludesInfrastructureInteraction,
  scopeIsExclusivelyInfrastructure,
} from "@/lib/audit-validation-scope"

const filterOptions = [
  { key: "button_click", label: "Button click", engine_gate: "cta_tracking", is_active: true, sort_order: 0 },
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
    expect(resolveShowInfrastructureIssues(["button_click", "form"], true, [...filterOptions])).toBe(false)
    expect(resolveShowInfrastructureIssues(["button_click", "form"], false, [...filterOptions])).toBe(false)
  })

  it("shows infrastructure when page load is part of a mixed diagnosis scope", () => {
    expect(resolveShowInfrastructureIssues(["page_load", "button_click"], true, [...filterOptions])).toBe(
      true
    )
    expect(resolveShowInfrastructureIssues(["page_load", "button_click"], false, [...filterOptions])).toBe(
      true
    )
    expect(resolveShowInfrastructureIssues(["page_load", "form"], false, [...filterOptions])).toBe(true)
  })

  it("shows infrastructure only when an infrastructure interaction is scoped and toggle is on", () => {
    expect(scopeIncludesInfrastructureInteraction(["page_load", "button_click"], [...filterOptions])).toBe(
      true
    )
  })

  it("always shows infrastructure when scope is exclusively page load", () => {
    expect(scopeIsExclusivelyInfrastructure(["page_load"], [])).toBe(true)
    expect(resolveShowInfrastructureIssues(["page_load"], false, [])).toBe(true)
    expect(resolveShowInfrastructureIssues(["page_load"], false, [...filterOptions])).toBe(true)
  })

  it("shows infrastructure in mixed-scope audits when page load is selected", () => {
    expect(resolveShowInfrastructureIssues(["page_load", "button_click"], true, [...filterOptions])).toBe(
      true
    )
    expect(resolveShowInfrastructureIssues(["page_load", "button_click"], false, [...filterOptions])).toBe(
      true
    )
  })

  it("builds validation summary with platform, interactions, and depth", () => {
    const summary = buildAuditValidationSummary(
      "gtm",
      ["button_click", "page_load"],
      "Quick (10 pages)",
      [...filterOptions],
      true
    )
    expect(summary.platformLabel).toBe("Google Tag Manager (GTM)")
    expect(summary.depthLabel).toBe("Quick (10 pages)")
    expect(summary.interactionLabels).toEqual(["Button click", "Page Load"])
    expect(summary.includesPageLoad).toBe(true)
    expect(summary.showPageLoadInfrastructure).toBe(true)
    expect(summary.validatesPlatform).toBe(true)
    expect(summary.validatesDepth).toBe(true)
  })
})

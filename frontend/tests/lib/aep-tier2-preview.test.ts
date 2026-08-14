import {
  previewRuleBadgeLabel,
  previewRuleBadgeToneClass,
} from "@/lib/aep-tier2-preview"

describe("aep-tier2-preview", () => {
  it("labels manual fix required distinctly from adjust", () => {
    expect(previewRuleBadgeLabel({ action: "manual_fix_required", summary: "" })).toBe("MANUAL")
    expect(previewRuleBadgeLabel({ action: "correct_existing_rule", summary: "" })).toBe("ADJUST")
    expect(
      previewRuleBadgeLabel({ action: "correct_existing_rule", summary: "", simulated: true })
    ).toBe("SIMULATED")
  })

  it("uses warning tone for manual fix badge", () => {
    expect(previewRuleBadgeToneClass({ action: "manual_fix_required", summary: "" })).toContain("red")
  })
})

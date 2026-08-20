import {
  displayInteractionTypeName,
  inferInteractionFilterKey,
  isTierBasedAudit,
  moveInteractionKeyBetweenTiers,
  resolveInteractionTierMarker,
  snapshotTierScopeApiFields,
  withDisplayTierScope,
  countIssueRowsByTier,
  visibleIssueTierDisplayKeys,
  rowMatchesTierFilters,
} from "@/lib/audit-tier-marker"

describe("audit-tier-marker", () => {
  const audit = {
    technical_details: {
      interaction_scope_mode: "tier",
      interaction_scope_tier_keys: ["tier_1", "tier_2", "tier_3", "not_applicable"],
      interaction_scope_by_tier: {
        tier_1: ["page_load", "button_click"],
        tier_2: ["form", "button_click"],
        tier_3: ["scroll"],
        not_applicable: ["hover"],
      },
    },
  }

  it("detects tier-based audits only", () => {
    expect(isTierBasedAudit(audit)).toBe(true)
    expect(isTierBasedAudit({ technical_details: {} })).toBe(false)
    expect(isTierBasedAudit({ technical_details: { interaction_scope_mode: "default" } })).toBe(
      false
    )
    expect(isTierBasedAudit(null)).toBe(false)
  })

  it("prefers T1 when a key appears in multiple tiers", () => {
    expect(resolveInteractionTierMarker(audit, "button_click")?.label).toBe("T1")
  })

  it("maps T2 T3 and non relevant", () => {
    expect(resolveInteractionTierMarker(audit, "form")?.label).toBe("T2")
    expect(resolveInteractionTierMarker(audit, "scroll")?.label).toBe("T3")
    expect(resolveInteractionTierMarker(audit, "hover")?.label).toBe("NR")
  })

  it("aliases page_view to page_load for markers", () => {
    expect(resolveInteractionTierMarker(audit, "page_view")?.label).toBe("T1")
  })

  it("returns null for default audits", () => {
    expect(
      resolveInteractionTierMarker(
        { technical_details: { interaction_scope_mode: "default" } },
        "page_load"
      )
    ).toBeNull()
  })

  it("does not show a URL as the interaction type name", () => {
    expect(
      displayInteractionTypeName({
        interaction_type: "https://xerago.ai/",
        interaction_filter_key: "page_load",
      })
    ).toBe("Page Load")
    expect(
      displayInteractionTypeName({
        interaction_type: "https://xerago.ai/",
        scenario_id: "cdp_adobe_page_load",
        details: "No Adobe Analytics page view beacon observed after load.",
      })
    ).toBe("Page Load")
    expect(inferInteractionFilterKey({ scenario_id: "cdp_gtm_page_load" })).toBe("page_load")
  })

  it("uses live catalog mapping when the audit snapshot omitted by_tier", () => {
    const merged = withDisplayTierScope({ technical_details: {} }, { tier_1: ["page_load"] })
    expect(isTierBasedAudit(merged)).toBe(true)
    expect(resolveInteractionTierMarker(merged, "page_load")?.label).toBe("T1")
    expect(
      withDisplayTierScope(
        { technical_details: { interaction_scope_mode: "default" } },
        { tier_1: ["page_load"] }
      )
    ).toEqual({ technical_details: { interaction_scope_mode: "default" } })
  })

  it("moves one interaction key to another tier and strips aliases", () => {
    expect(
      moveInteractionKeyBetweenTiers(
        {
          tier_1: ["button_click"],
          tier_2: ["page_load", "form"],
          tier_3: ["scroll"],
        },
        "page_view",
        "tier_1"
      )
    ).toEqual({
      tier_1: ["button_click", "page_view"],
      tier_2: ["form"],
      tier_3: ["scroll"],
    })
  })

  it("snapshots only selected tiers for the start payload", () => {
    expect(
      snapshotTierScopeApiFields({
        mode: "tier",
        tierKeys: ["tier_1", "not_applicable"],
        byTier: {
          tier_1: ["page_load"],
          tier_2: ["form"],
          not_applicable: ["hover"],
        },
      })
    ).toEqual({
      interaction_scope_mode: "tier",
      interaction_scope_tier_keys: ["tier_1", "not_applicable"],
      interaction_scope_by_tier: {
        tier_1: ["page_load"],
        not_applicable: ["hover"],
      },
    })
    expect(snapshotTierScopeApiFields({ mode: "default", tierKeys: ["tier_1"] })).toEqual({})
  })

  it("counts FAIL/WARN/ORPHAN rows by T1 T2 T3", () => {
    const rows = [
      { status: "FAIL", interaction_filter_key: "page_load" },
      { status: "WARN", interaction_filter_key: "form" },
      { status: "ORPHAN", interaction_filter_key: "scroll" },
      { status: "FAIL", interaction_filter_key: "button_click" },
      { status: "PASS", interaction_filter_key: "page_load" },
      { status: "FAIL", interaction_filter_key: "hover" },
    ]
    expect(countIssueRowsByTier(rows, audit)).toEqual({
      tier_1: 2,
      tier_2: 1,
      tier_3: 1,
    })
  })

  it("shows only selected T1/T2/T3 lines when a tier filter is active", () => {
    expect(visibleIssueTierDisplayKeys([])).toEqual(["tier_1", "tier_2", "tier_3"])
    expect(visibleIssueTierDisplayKeys(["tier_1"])).toEqual(["tier_1"])
    expect(visibleIssueTierDisplayKeys(["tier_1", "tier_3"])).toEqual(["tier_1", "tier_3"])
    expect(visibleIssueTierDisplayKeys(["not_applicable"])).toEqual([])
  })

  it("matches row filters by resolved tier", () => {
    const failClick = { status: "FAIL", interaction_filter_key: "button_click" }
    expect(rowMatchesTierFilters(failClick, [], audit)).toBe(true)
    expect(rowMatchesTierFilters(failClick, ["tier_1"], audit)).toBe(true)
    expect(rowMatchesTierFilters(failClick, ["tier_2"], audit)).toBe(false)
    expect(
      rowMatchesTierFilters({ interaction_filter_key: "form" }, ["tier_2"], audit)
    ).toBe(true)
  })
})

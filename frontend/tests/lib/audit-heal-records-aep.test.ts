import {
  isHealRecordReadyForRollback,
  mergeAepHealRecordsFromBackend,
  readHealRecords,
} from "@/lib/audit-heal-records"

const PROJECT_ID = 321
const URL = "https://xerabankaep.xerago.com/"
const KEY_PAGE_VIEW = `${URL}::Interaction Tracking Audit::aep_page_view::0`
const KEY_SCROLL = `${URL}::Interaction Tracking Audit::aep_scroll_tracking::1`

function manifest(overrides: Record<string, unknown> = {}) {
  return {
    property_id: "PRtest123",
    healed_by_email: "admin@example.com",
    heal_context: {
      row_keys: [KEY_PAGE_VIEW, KEY_SCROLL],
      categories: ["Interaction Tracking Audit"],
      issue_types: ["FAIL"],
    },
    created: {
      rules: [
        { id: "RL1", scenario_id: "aep_page_view" },
        { id: "RL2", scenario_id: "aep_scroll_tracking" },
      ],
      data_elements: [{ id: "DE1", scenario_id: "aep_page_view" }],
    },
    ...overrides,
  }
}

function backendResponse(configs: Array<Record<string, unknown>>) {
  return { project_id: PROJECT_ID, configurations: configs }
}

beforeEach(() => {
  localStorage.clear()
})

describe("mergeAepHealRecordsFromBackend", () => {
  it("materializes healed records with the REAL actor for other browsers", () => {
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_52_1720000000",
          completion_details: {
            implementation_completed_at: "2026-07-11T10:00:00+00:00",
            aep_heal_manifest: manifest(),
          },
        },
      ])
    )

    const record = merged[KEY_PAGE_VIEW]
    expect(record).toBeDefined()
    expect(record.platform).toBe("aep_websdk")
    expect(record.configId).toBe(52)
    expect(record.implementationId).toBe("aep_impl_52_1720000000")
    expect(record.rolledBack).toBeFalsy()
    const healedEvent = record.history.find((event) => event.action === "healed")
    // No "Unknown user": the manifest's healed_by_email is carried through.
    expect(healedEvent?.userName || healedEvent?.userEmail).toBeTruthy()
    expect(merged[KEY_SCROLL]).toBeDefined()
    // Persisted for the next render.
    expect(readHealRecords(PROJECT_ID)[KEY_PAGE_VIEW]).toBeDefined()
  })

  it("maps per-rule rolled_back flags and the rollback's own timestamp/actor", () => {
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_52_1720000000",
          completion_details: {
            implementation_completed_at: "2026-07-11T10:00:00+00:00",
            aep_heal_manifest: manifest({
              created: {
                rules: [
                  { id: "RL1", scenario_id: "aep_page_view", rolled_back: true },
                  { id: "RL2", scenario_id: "aep_scroll_tracking" },
                ],
                data_elements: [],
              },
            }),
            aep_rollback_result: {
              completed_at: "2026-07-11T12:34:00+00:00",
              rolled_back_by_email: "admin@example.com",
            },
          },
        },
      ])
    )

    expect(merged[KEY_PAGE_VIEW].rolledBack).toBe(true)
    expect(merged[KEY_PAGE_VIEW].implementationId).toBeUndefined()
    expect(merged[KEY_PAGE_VIEW].rolledBackAt).toBe("2026-07-11T12:34:00+00:00")
    expect(merged[KEY_SCROLL].rolledBack).toBeFalsy() // partial rollback: other row stays active
    expect(merged[KEY_SCROLL].implementationId).toBe("aep_impl_52_1720000000")
  })

  it("binds rows by STRICT scenario-segment equality, never substring", () => {
    const trickyKey = `${URL}aep_page_view_landing::Interaction Tracking Audit::aep_page_view_spa::0`
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_52_1",
          completion_details: {
            aep_heal_manifest: manifest({
              heal_context: { row_keys: [trickyKey] },
              created: {
                // Only aep_page_view exists — the row's scenario is
                // aep_page_view_spa, so NOTHING must bind (includes() would).
                rules: [{ id: "RL1", scenario_id: "aep_page_view" }],
                data_elements: [],
              },
            }),
          },
        },
      ])
    )
    expect(merged[trickyKey]).toBeUndefined()
  })

  it("lets the NEWEST config's manifest win when row keys overlap", () => {
    const oldManifest = manifest() // active in the stale older config
    const newManifest = manifest({
      created: {
        rules: [
          { id: "RL1", scenario_id: "aep_page_view", rolled_back: true },
          { id: "RL2", scenario_id: "aep_scroll_tracking", rolled_back: true },
        ],
        data_elements: [],
      },
      rolled_back: true,
    })
    // Backend returns newest-first; the merge must still let config 60 win.
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 60,
          implementation_id: "aep_impl_60_2",
          completion_details: { aep_heal_manifest: newManifest },
        },
        {
          id: 52,
          implementation_id: "aep_impl_52_1",
          completion_details: { aep_heal_manifest: oldManifest },
        },
      ])
    )
    expect(merged[KEY_PAGE_VIEW].rolledBack).toBe(true)
    expect(merged[KEY_PAGE_VIEW].implementationId).toBeUndefined()
  })

  it("archives stale AEP-only local records but keeps Heal Status history", () => {
    localStorage.setItem(
      `audit_heal_records_${PROJECT_ID}`,
      JSON.stringify({
        [KEY_PAGE_VIEW]: {
          rowKey: "Interaction Tracking Audit::aep_page_view::0",
          url: URL,
          issueTypes: ["FAIL"],
          categories: [],
          platform: "aep_websdk",
          implementationId: "aep_impl_ghost_1",
          healedAt: "2026-07-01T00:00:00+00:00",
          verificationStatus: "verified",
          history: [],
        },
        "https://other.example/::cat::scn::0": {
          rowKey: "cat::scn::0",
          url: "https://other.example/",
          issueTypes: [],
          categories: [],
          platform: "gtm",
          implementationId: "gtm_impl_1",
          healedAt: "2026-07-01T00:00:00+00:00",
          history: [],
        },
      })
    )
    const merged = mergeAepHealRecordsFromBackend(PROJECT_ID, backendResponse([]))
    expect(merged[KEY_PAGE_VIEW]).toBeDefined()
    expect(merged[KEY_PAGE_VIEW]?.archived).toBe(true)
    expect(isHealRecordReadyForRollback(merged[KEY_PAGE_VIEW], "aep_websdk")).toBe(false)
    expect(merged["https://other.example/::cat::scn::0"]).toBeDefined() // GTM record untouched
  })

  it("preserves verifying AEP local records while manifesto still lags", () => {
    localStorage.setItem(
      `audit_heal_records_${PROJECT_ID}`,
      JSON.stringify({
        [KEY_PAGE_VIEW]: {
          rowKey: "Interaction Tracking Audit::aep_page_view::0",
          url: URL,
          issueTypes: ["FAIL"],
          categories: [],
          platform: "aep_websdk",
          implementationId: "aep_impl_just_healed",
          healedAt: "2026-07-01T00:00:00+00:00",
          verificationStatus: "verifying",
          history: [
            {
              action: "healed",
              at: "2026-07-01T00:00:00+00:00",
              implementationId: "aep_impl_just_healed",
            },
          ],
        },
      })
    )
    const merged = mergeAepHealRecordsFromBackend(PROJECT_ID, backendResponse([]))
    expect(merged[KEY_PAGE_VIEW]?.implementationId).toBe("aep_impl_just_healed")
    expect(isHealRecordReadyForRollback(merged[KEY_PAGE_VIEW], "aep_websdk")).toBe(true)
  })
})

// --- Heal history resource names (2026-07-13): the panel must show WHAT was
// created/removed (manifest rule names, Preview-dialog wording), because the
// implementation id can't be matched to anything in Adobe.
import { healEventResourceSummary } from "@/lib/audit-heal-records"

describe("heal history resource names from the manifest", () => {
  const NAMED_RULES = [
    {
      id: "RL1",
      scenario_id: "aep_page_view",
      name: "AEP Heal - Page View sendEvent",
    },
    {
      id: "RL2",
      scenario_id: "aep_scroll_tracking",
      name: "AEP Heal - Scroll Depth sendEvent",
    },
  ]

  it("healed events carry the row's created rule names + data element count", () => {
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_52_1720000000",
          completion_details: {
            implementation_completed_at: "2026-07-11T10:00:00+00:00",
            aep_heal_manifest: manifest({
              created: {
                rules: NAMED_RULES,
                data_elements: [
                  { id: "DE1", scenario_id: "aep_page_view", name: "AEP Heal - Page View XDM" },
                ],
              },
            }),
          },
        },
      ])
    )

    const healed = merged[KEY_PAGE_VIEW].history.find((e) => e.action === "healed")
    expect(healed?.createdRuleNames).toEqual(["AEP Heal - Page View sendEvent"])
    expect(healed?.createdDataElementCount).toBe(1)
    // The scroll row gets ITS OWN rule, not the page-view one.
    const scrollHealed = merged[KEY_SCROLL].history.find((e) => e.action === "healed")
    expect(scrollHealed?.createdRuleNames).toEqual(["AEP Heal - Scroll Depth sendEvent"])
    expect(scrollHealed?.createdDataElementCount).toBeUndefined()
  })

  it("rolled_back events carry the removed rule names", () => {
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_52_1720000000",
          completion_details: {
            implementation_completed_at: "2026-07-11T10:00:00+00:00",
            aep_heal_manifest: manifest({
              created: {
                rules: [
                  { ...NAMED_RULES[0], rolled_back: true },
                  NAMED_RULES[1],
                ],
                data_elements: [],
              },
            }),
            aep_rollback_result: { completed_at: "2026-07-11T12:34:00+00:00" },
          },
        },
      ])
    )

    const rolledBack = merged[KEY_PAGE_VIEW].history.find(
      (e) => e.action === "rolled_back"
    )
    expect(rolledBack?.removedRuleNames).toEqual(["AEP Heal - Page View sendEvent"])
  })

  it("names survive a re-merge (duplicate-event consolidation must not drop them)", () => {
    const response = backendResponse([
      {
        id: 52,
        implementation_id: "aep_impl_52_1720000000",
        completion_details: {
          implementation_completed_at: "2026-07-11T10:00:00+00:00",
          aep_heal_manifest: manifest({
            created: { rules: NAMED_RULES, data_elements: [] },
          }),
        },
      },
    ])
    mergeAepHealRecordsFromBackend(PROJECT_ID, response)
    // Second merge consolidates the prior stored event with the fresh one.
    const merged = mergeAepHealRecordsFromBackend(PROJECT_ID, response)

    const healed = merged[KEY_PAGE_VIEW].history.find((e) => e.action === "healed")
    expect(healed?.createdRuleNames).toEqual(["AEP Heal - Page View sendEvent"])
    expect(healed?.scenarioId).toBe("aep_page_view")
    expect(merged[KEY_PAGE_VIEW].history.filter((e) => e.action === "healed")).toHaveLength(1)
  })
})

describe("healEventResourceSummary wording (Preview-dialog family)", () => {
  it("formats created rules with the data-element suffix", () => {
    expect(
      healEventResourceSummary({
        action: "healed",
        at: "2026-07-13T10:00:00+00:00",
        createdRuleNames: ["AEP Heal - Click: Read More [a7ad9c]"],
        createdDataElementCount: 1,
      })
    ).toBe("Created rule: AEP Heal - Click: Read More [a7ad9c] and 1 data element")
    expect(
      healEventResourceSummary({
        action: "healed",
        at: "2026-07-13T10:00:00+00:00",
        createdRuleNames: ["Rule A", "Rule B"],
        createdDataElementCount: 2,
      })
    ).toBe("Created rules: Rule A, Rule B and 2 data elements")
    expect(
      healEventResourceSummary({
        action: "healed",
        at: "2026-07-13T10:00:00+00:00",
        createdRuleNames: ["Rule A"],
      })
    ).toBe("Created rule: Rule A")
  })

  it("formats removed rules and returns null when no names exist", () => {
    expect(
      healEventResourceSummary({
        action: "rolled_back",
        at: "2026-07-13T10:00:00+00:00",
        removedRuleNames: ["AEP Heal - Click: Read More [a7ad9c]"],
      })
    ).toBe("Removed rule: AEP Heal - Click: Read More [a7ad9c]")
    // Older local records without manifest names keep today's display.
    expect(
      healEventResourceSummary({ action: "healed", at: "2026-07-13T10:00:00+00:00" })
    ).toBeNull()
    expect(
      healEventResourceSummary({ action: "rolled_back", at: "2026-07-13T10:00:00+00:00" })
    ).toBeNull()
  })
})

describe("canonical flat-list manifests (develop step3 refactor, §13.5)", () => {
  // finalize_manifest_for_storage persists created as a FLAT LIST whose entries carry
  // type: "rule" | "data_element". A reader pinned to the legacy nested shape silently
  // drops every AEP heal record (no Healed status, no rollback buttons cross-browser).
  it("materializes records from a flat created list exactly like the nested shape", () => {
    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      {
        project_id: PROJECT_ID,
        configurations: [
          {
            id: 61,
            implementation_id: "aep_impl_61_1790000000",
            completion_details: {
              implementation_completed_at: "2026-07-13T18:00:00+00:00",
              aep_heal_manifest: {
                property_id: "PRtest123",
                healed_by_email: "admin@example.com",
                heal_context: {
                  row_keys: [KEY_PAGE_VIEW],
                  categories: ["Interaction Tracking Audit"],
                  issue_types: ["FAIL"],
                },
                created: [
                  {
                    type: "rule",
                    id: "RL9",
                    name: "AEP Heal - Click: Read More [a7ad9c]",
                    scenario_id: "aep_page_view",
                  },
                  { type: "data_element", id: "DE9", scenario_id: "aep_page_view" },
                ],
              },
            },
          },
        ],
      }
    )

    const record = merged[KEY_PAGE_VIEW]
    expect(record).toBeDefined()
    expect(record.implementationId).toBe("aep_impl_61_1790000000")
    const healedEvent = record.history.find((event) => event.action === "healed")
    expect(healedEvent?.createdRuleNames).toEqual([
      "AEP Heal - Click: Read More [a7ad9c]",
    ])
    expect(healedEvent?.createdDataElementCount).toBe(1)
  })

  it("characterization: legacy completion_details without proof fields still merge", () => {
    const completion_details = {
      implementation_completed_at: "2026-07-11T10:00:00+00:00",
      flow: "aep_websdk_heal",
      heal_plan: { fixes: [{ scenario_id: "aep_page_view" }] },
      correlation_id: "heal-legacy",
      heal_url: URL,
      aep_heal_manifest: manifest(),
      // Intentionally omit proof / recheck_proof / verification_status
    }
    expect(completion_details).not.toHaveProperty("proof")
    expect(completion_details).not.toHaveProperty("recheck_proof")
    expect(completion_details).not.toHaveProperty("verification_status")

    const merged = mergeAepHealRecordsFromBackend(
      PROJECT_ID,
      backendResponse([
        {
          id: 52,
          implementation_id: "aep_impl_legacy",
          completion_details,
        },
      ])
    )

    expect(merged[KEY_PAGE_VIEW]).toBeDefined()
    expect(merged[KEY_PAGE_VIEW].implementationId).toBe("aep_impl_legacy")
    expect(merged[KEY_PAGE_VIEW].verificationStatus).toBeUndefined()
  })
})

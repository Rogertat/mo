import { mergeAepHealRecordsFromBackend, readHealRecords } from "@/lib/audit-heal-records"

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

  it("prunes stale AEP-only local records whose deploy no manifest carries", () => {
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
    expect(merged[KEY_PAGE_VIEW]).toBeUndefined() // ghost pruned
    expect(merged["https://other.example/::cat::scn::0"]).toBeDefined() // GTM record untouched
  })
})

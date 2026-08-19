import {
  buildAepHealVerificationResults,
  buildAepVerificationBanner,
  runAepPostHealVerification,
} from "../../lib/audit-aep-heal-verify"
import {
  readHealRecords,
  saveHealRecordsForBatch,
  writeHealRecords,
  healStatusLabel,
} from "../../lib/audit-heal-records"

function installBrowserStubs() {
  const store = new Map<string, string>()
  const storage = {
    getItem: (key: string) => (store.has(key) ? store.get(key)! : null),
    setItem: (key: string, value: string) => {
      store.set(key, String(value))
    },
    removeItem: (key: string) => {
      store.delete(key)
    },
    clear: () => store.clear(),
    get length() {
      return store.size
    },
    key: (index: number) => Array.from(store.keys())[index] ?? null,
  }
  Object.defineProperty(globalThis, "localStorage", {
    value: storage,
    configurable: true,
  })
  Object.defineProperty(globalThis, "sessionStorage", {
    value: storage,
    configurable: true,
  })
}

describe("audit-aep-heal-verify", () => {
  const projectId = 88021
  const storageKey =
    "https://example.com/::Interaction Tracking Audit::web.webinteraction.linkClicks::0"

  beforeEach(() => {
    installBrowserStubs()
    writeHealRecords(projectId, {})
    global.fetch = jest.fn(async () => ({
        ok: true,
        json: async () => ({
          status: "ok",
          verification_status: "VERIFIED",
          proof: {
            all_pass: true,
            rows: [
              {
                row_key: "web.webinteraction.linkClicks",
                scenario_id: "web.webinteraction.linkClicks",
                status: "PASS",
                expected_event_type: "web.webinteraction.linkClicks",
              },
            ],
          },
        }),
      })) as unknown as typeof fetch
  })

  afterEach(() => {
    jest.restoreAllMocks()
  })

  it("maps PASS /interact rows to verified heal status", () => {
    const results = buildAepHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "web.webinteraction.linkClicks",
          status: "FAIL",
          url: "https://example.com/",
          category: "Interaction Tracking Audit",
        },
      },
      proof: {
        status: "ok",
        verification_status: "VERIFIED",
        proof: {
          rows: [
            {
              scenario_id: "web.webinteraction.linkClicks",
              status: "PASS",
            },
          ],
        },
      },
    })

    expect(results[storageKey]?.verificationStatus).toBe("verified")
    expect(results[storageKey]?.afterStatus).toBe("PASS")
    expect(results[storageKey]?.analyticsProof?.network_beacon).toBe(true)
  })

  it("maps LOW_CONFIDENCE rows to inconclusive heal status", () => {
    const results = buildAepHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "web.webinteraction.linkClicks",
          status: "FAIL",
          url: "https://example.com/",
          category: "Interaction Tracking Audit",
        },
      },
      proof: {
        status: "ok",
        verification_status: "INCONCLUSIVE",
        proof: {
          rows: [
            {
              scenario_id: "web.webinteraction.linkClicks",
              status: "LOW_CONFIDENCE",
            },
          ],
        },
      },
    })

    expect(results[storageKey]?.verificationStatus).toBe("inconclusive")
    expect(healStatusLabel({ action: "healed", at: "", verificationStatus: "inconclusive" })).toBe(
      "Verification inconclusive"
    )
  })

  it("maps FAIL /interact rows to failed heal status", () => {
    const results = buildAepHealVerificationResults({
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "web.webinteraction.linkClicks",
          status: "FAIL",
          url: "https://example.com/",
        },
      },
      proof: {
        status: "ok",
        verification_status: "PROOF_FAILED",
        proof: {
          rows: [
            {
              scenario_id: "web.webinteraction.linkClicks",
              status: "FAIL",
              note: "no matching interact beacon",
            },
          ],
        },
      },
    })

    expect(results[storageKey]?.verificationStatus).toBe("failed")
    expect(results[storageKey]?.afterStatus).toBe("FAIL")
  })

  it("stores verifying for AEP heal while /interact proof runs", () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/",
      implementationId: "aep_impl_1",
      configId: 42,
      issueTypes: ["Button / CTA"],
      categories: ["Interaction Tracking Audit"],
      scenarioIds: ["web.webinteraction.linkClicks"],
      platform: "aep_websdk",
    })

    const record = readHealRecords(projectId)[storageKey]
    expect(record.verificationStatus).toBe("verifying")
    expect(healStatusLabel(record.history?.[0] || { action: "healed", at: "" })).toBe(
      "Verifying…"
    )
  })

  it("runAepPostHealVerification writes verified onto heal records", async () => {
    saveHealRecordsForBatch(projectId, {
      rowKeys: [storageKey],
      url: "https://example.com/",
      implementationId: "aep_impl_1",
      configId: 42,
      issueTypes: ["Button / CTA"],
      categories: ["Interaction Tracking Audit"],
      scenarioIds: ["web.webinteraction.linkClicks"],
      platform: "aep_websdk",
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "web.webinteraction.linkClicks",
          status: "FAIL",
          url: "https://example.com/",
        },
      },
    })

    const summary = await runAepPostHealVerification({
      projectId,
      configId: 42,
      rowKeys: [storageKey],
      beforeSnapshots: {
        [storageKey]: {
          scenarioId: "web.webinteraction.linkClicks",
          status: "FAIL",
          url: "https://example.com/",
        },
      },
      settleMs: 0,
    })

    expect(summary.rowResults[storageKey]?.verificationStatus).toBe("verified")
    expect(readHealRecords(projectId)[storageKey]?.verificationStatus).toBe("verified")
    expect(
      healStatusLabel(readHealRecords(projectId)[storageKey]?.history?.[0] || { action: "healed", at: "" })
    ).toBe("Verification passed")
  })

  it("buildAepVerificationBanner stays aligned with History-cell statuses", () => {
    expect(
      buildAepVerificationBanner({
        verificationStatuses: ["verified"],
        fallbackVerified: 0,
        fallbackFailed: 1,
      })?.kind
    ).toBe("passed")

    expect(
      buildAepVerificationBanner({
        verificationStatuses: ["failed"],
        fallbackVerified: 1,
        fallbackFailed: 0,
      })?.message
    ).toMatch(/Verification failed/)

    expect(
      buildAepVerificationBanner({
        verificationStatuses: ["verified", "failed"],
      })?.kind
    ).toBe("mixed")

    expect(
      buildAepVerificationBanner({
        verificationStatuses: [],
        fallbackVerified: 1,
        fallbackFailed: 0,
      })?.kind
    ).toBe("passed")
  })
})

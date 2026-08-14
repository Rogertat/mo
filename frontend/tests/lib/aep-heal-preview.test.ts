/**
 * Heal Preview (Phase 4 "Preview first") — frontend half of the no-drift guarantee.
 *
 * The backend verifies a preview fingerprint by recomputing the plan from the request
 * body, so the guarantee only holds if the preview and the trigger send byte-identical
 * selections. These tests lock that in: both calls build their body through the same
 * builder, the trigger only adds `deploy_request_id` + `preview_fingerprint`, and the
 * error statuses the dialog acts on (428 credentials, 409 plan drift) surface as
 * ApiError with the real HTTP status.
 */
// The heal service pulls server actions transitively; they are irrelevant here and
// carry Vite-only syntax jest cannot parse.
jest.mock("@/app/actions", () => ({
  saveProjectCompleteDetailsAction: jest.fn(),
  getKpiRelationships: jest.fn(),
}))
// Interaction mappings normally load over HTTP; identity-mapping keeps the test hermetic
// while BOTH the preview and the trigger still flow through the same function.
jest.mock("@/lib/audit-heal-scenario-registry", () => ({
  ensureHealInteractionMappingsLoaded: jest.fn(async () => undefined),
  collectIssueTypesFromHealContext: jest.fn((issueTypes: string[]) => issueTypes),
}))
jest.mock("@/lib/api/autotag-api", () => ({
  getAutotagByProject: jest.fn(async () => ({ configurations: [{ id: 61 }] })),
  triggerDynamicImplementation: jest.fn(),
  updateConfigDirect: jest.fn(),
}))
jest.mock("@/lib/api/configuration-api", () => ({
  fetchIntegrationCredentials: jest.fn(),
  fetchPlatformIntegrationStatus: jest.fn(async () => ({
    platforms: {
      gtm: { integration: "gtm", connected: false, status: "disconnected" },
      adobe_launch: { integration: "adobe_launch", connected: false, status: "disconnected" },
      adobe_experience_platform: {
        integration: "adobe_experience_platform",
        connected: true,
        status: "connected",
      },
    },
  })),
  ensureHealAutotagConfig: jest.fn(async () => ({
    ok: true,
    config_id: 99,
    project_id: 396,
    status: "configured",
  })),
}))

import { ApiError } from "@/lib/api-config"
import { getAutotagByProject } from "@/lib/api/autotag-api"
import {
  ensureHealAutotagConfig,
  fetchPlatformIntegrationStatus,
} from "@/lib/api/configuration-api"
import { isCredentialsRequiredError } from "@/lib/api/approvals-api"
import {
  previewAepAutoHeal,
  runAuditAutoHealDeploy,
  type AuditAutoHealOptions,
} from "@/lib/audit-auto-heal-service"

const mockedGetAutotagByProject = getAutotagByProject as jest.MockedFunction<
  typeof getAutotagByProject
>
const mockedEnsureHealAutotagConfig = ensureHealAutotagConfig as jest.MockedFunction<
  typeof ensureHealAutotagConfig
>
const mockedFetchPlatformStatus = fetchPlatformIntegrationStatus as jest.MockedFunction<
  typeof fetchPlatformIntegrationStatus
>

const PREVIEW_RESPONSE = {
  preview_fingerprint: "fp-abc123",
  property_id: "PRtest123",
  environment: "staging",
  nothing_to_do: false,
  headline: "This heal will add: 1 new tracking rule. Nothing changes until you confirm.",
  extension: { action: "reuse_existing", extension_id: "EX1", summary: "Uses the existing extension." },
  datastream_binding: { will_bind: true, summary: "Points the datastream at the saved dataset." },
  library: { environment: "staging", summary: "Build and publish the staging library." },
  rules: [{ name: "AEP Heal - Dropdown sendEvent", action: "create", summary: "Add tracking rule." }],
  data_elements: [{ name: "AEP Heal - Dropdown XDM", action: "create", summary: "Create data element." }],
  skipped_scenarios: [],
  grouped_scenarios: [],
}

const HEAL_OPTIONS: AuditAutoHealOptions = {
  deployAllGoals: false,
  rowKeys: ["https://localhost:8443/interactions.html::row1"],
  scenarioIds: ["aep_dropdown_tracking"],
  rows: [
    {
      scenario_id: "aep_dropdown_tracking",
      category: "Selection Interactions",
      scenario_title: "Dropdown menus",
      row_key: "row1",
      source_url: "https://localhost:8443/interactions.html",
      interaction_filter_key: "dropdown",
      element_metadata: { selector: "#ixDropdown" },
    },
  ],
  publishEnvironment: "staging" as AuditAutoHealOptions["publishEnvironment"],
  originalAuditId: 42,
}

type FetchCall = { url: string; body: Record<string, unknown> }

function installFetchRecorder(responses: Array<{ status: number; body: unknown }>): FetchCall[] {
  const calls: FetchCall[] = []
  let index = 0
  global.fetch = jest.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), body: JSON.parse(String(init?.body || "{}")) })
    const next = responses[Math.min(index, responses.length - 1)]
    index += 1
    return {
      ok: next.status >= 200 && next.status < 300,
      status: next.status,
      json: async () => next.body,
    }
  }) as unknown as typeof fetch
  return calls
}

beforeEach(() => {
  mockedGetAutotagByProject.mockReset()
  mockedGetAutotagByProject.mockResolvedValue({ configurations: [{ id: 61 }] })
  mockedEnsureHealAutotagConfig.mockReset()
  mockedEnsureHealAutotagConfig.mockResolvedValue({
    ok: true,
    config_id: 99,
    project_id: 396,
    status: "configured",
  })
  mockedFetchPlatformStatus.mockReset()
  mockedFetchPlatformStatus.mockResolvedValue({
    platforms: {
      gtm: { integration: "gtm", connected: false, status: "disconnected" },
      adobe_launch: { integration: "adobe_launch", connected: false, status: "disconnected" },
      adobe_experience_platform: {
        integration: "adobe_experience_platform",
        connected: true,
        status: "connected",
      },
    },
  })
})

describe("previewAepAutoHeal", () => {
  it("POSTs the selection to /aep/heal-preview and returns the parsed preview", async () => {
    const calls = installFetchRecorder([{ status: 200, body: PREVIEW_RESPONSE }])

    const preview = await previewAepAutoHeal(396, ["Selection Interactions"], ["Selection"], HEAL_OPTIONS)

    expect(calls).toHaveLength(1)
    expect(calls[0].url).toContain("/aep/heal-preview")
    expect(calls[0].body.config_id).toBe(61)
    expect(calls[0].body.project_id).toBe(396)
    expect(calls[0].body.scenario_ids).toEqual(["aep_dropdown_tracking"])
    // Previews never carry approval or fingerprint fields.
    expect(calls[0].body).not.toHaveProperty("deploy_request_id")
    expect(calls[0].body).not.toHaveProperty("preview_fingerprint")
    expect(preview.preview_fingerprint).toBe("fp-abc123")
    expect(preview.nothing_to_do).toBe(false)
    expect(mockedEnsureHealAutotagConfig).not.toHaveBeenCalled()
  })

  it("ensures a project config from App Integrations when none exists", async () => {
    mockedGetAutotagByProject
      .mockResolvedValueOnce({ configurations: [] })
      .mockResolvedValueOnce({ configurations: [{ id: 99 }] })
    const calls = installFetchRecorder([{ status: 200, body: PREVIEW_RESPONSE }])

    await previewAepAutoHeal(396, ["Selection Interactions"], ["Selection"], HEAL_OPTIONS)

    expect(mockedFetchPlatformStatus).toHaveBeenCalled()
    expect(mockedEnsureHealAutotagConfig).toHaveBeenCalledWith({
      projectId: 396,
      platform: "aep_websdk",
    })
    expect(calls[0].body.config_id).toBe(99)
  })

  it("throws when App Integrations AEP is not connected and no project config exists", async () => {
    mockedGetAutotagByProject.mockResolvedValue({ configurations: [] })
    mockedFetchPlatformStatus.mockResolvedValue({
      platforms: {
        gtm: { integration: "gtm", connected: false, status: "disconnected" },
        adobe_launch: { integration: "adobe_launch", connected: false, status: "disconnected" },
        adobe_experience_platform: {
          integration: "adobe_experience_platform",
          connected: false,
          status: "disconnected",
        },
      },
    })

    await expect(
      previewAepAutoHeal(396, ["Selection Interactions"], ["Selection"], HEAL_OPTIONS)
    ).rejects.toThrow(/Connect AEP Web SDK under Configuration → App Integrations/)
    expect(mockedEnsureHealAutotagConfig).not.toHaveBeenCalled()
  })

  it("throws a 428 ApiError the credentials dialog can act on", async () => {
    installFetchRecorder([
      { status: 428, body: { detail: "Adobe credentials required — enter them for this session" } },
    ])

    const err = await previewAepAutoHeal(396, [], [], HEAL_OPTIONS).catch((e) => e)

    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(428)
    expect(isCredentialsRequiredError(err)).toBe(true)
  })
})

describe("preview → apply body parity (the no-drift contract)", () => {
  it("the trigger sends the preview's exact selection plus only the fingerprint and request id", async () => {
    const calls = installFetchRecorder([
      { status: 200, body: PREVIEW_RESPONSE },
      { status: 200, body: { implementation_id: "aep_impl_61_1", status: "started" } },
    ])

    await previewAepAutoHeal(396, ["Selection Interactions"], ["Selection"], HEAL_OPTIONS)
    await runAuditAutoHealDeploy(396, ["Selection Interactions"], ["Selection"], "aep_websdk", {
      ...HEAL_OPTIONS,
      previewFingerprint: "fp-abc123",
    })

    expect(calls).toHaveLength(2)
    const [previewCall, triggerCall] = calls
    expect(triggerCall.url).toContain("/aep/trigger-implementation")
    expect(triggerCall.body.preview_fingerprint).toBe("fp-abc123")

    // Strip the trigger-only fields; everything else must be byte-identical — the
    // backend recomputes the plan from these fields and matches the fingerprint.
    const { preview_fingerprint, deploy_request_id, ...triggerSelection } = triggerCall.body
    expect(triggerSelection).toEqual(previewCall.body)
  })

  it("surfaces the backend's 409 plan-drift rejection as an ApiError", async () => {
    installFetchRecorder([
      { status: 409, body: { detail: "The heal plan changed since it was previewed." } },
    ])

    const err = await runAuditAutoHealDeploy(396, [], [], "aep_websdk", {
      ...HEAL_OPTIONS,
      previewFingerprint: "fp-stale",
    }).catch((e) => e)

    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(409)
    expect(isCredentialsRequiredError(err)).toBe(false)
  })

  it("omits the fingerprint when no preview ran (legacy / approvals replay path)", async () => {
    const calls = installFetchRecorder([
      { status: 200, body: { implementation_id: "aep_impl_61_2", status: "started" } },
    ])

    await runAuditAutoHealDeploy(396, [], [], "aep_websdk", HEAL_OPTIONS)

    expect(calls[0].body.preview_fingerprint).toBeUndefined()
  })

  it("characterization: approvals replay includes deploy_request_id when provided", async () => {
    const calls = installFetchRecorder([
      { status: 200, body: { implementation_id: "aep_impl_61_3", status: "started" } },
    ])

    await runAuditAutoHealDeploy(396, ["Selection Interactions"], ["Selection"], "aep_websdk", {
      ...HEAL_OPTIONS,
      deployRequestId: 88,
    })

    expect(calls[0].body.deploy_request_id).toBe(88)
    expect(calls[0].body.preview_fingerprint).toBeUndefined()
  })

  it("ensures a project config before AEP trigger when none exists", async () => {
    mockedGetAutotagByProject
      .mockResolvedValueOnce({ configurations: [] }) // shared resolve in runAuditAutoHealDeploy
      .mockResolvedValueOnce({ configurations: [] }) // resolveAepHealConfigId first lookup
      .mockResolvedValueOnce({ configurations: [{ id: 99 }] }) // after ensure
    const calls = installFetchRecorder([
      { status: 200, body: { implementation_id: "aep_impl_99_1", status: "started" } },
    ])

    const result = await runAuditAutoHealDeploy(
      396,
      ["Selection Interactions"],
      ["Selection"],
      "aep_websdk",
      HEAL_OPTIONS
    )

    expect(mockedEnsureHealAutotagConfig).toHaveBeenCalledWith({
      projectId: 396,
      platform: "aep_websdk",
    })
    expect(result.configId).toBe(99)
    expect(calls[0].body.config_id).toBe(99)
  })
})

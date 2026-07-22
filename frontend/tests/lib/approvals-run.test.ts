/**
 * Release 0 characterization — Approve & Run replay carries deploy_request_id.
 */
jest.mock("@/app/actions", () => ({
  saveProjectCompleteDetailsAction: jest.fn(),
  getKpiRelationships: jest.fn(),
}))
jest.mock("@/lib/audit-heal-scenario-registry", () => ({
  ensureHealInteractionMappingsLoaded: jest.fn(async () => undefined),
  collectIssueTypesFromHealContext: jest.fn((issueTypes: string[]) => issueTypes),
}))
jest.mock("@/lib/api/autotag-api", () => ({
  getAutotagByProject: jest.fn(async () => ({ configurations: [{ id: 20 }] })),
  triggerDynamicImplementation: jest.fn(),
  updateConfigDirect: jest.fn(),
}))

import type { DeployRequest } from "@/lib/api/approvals-api"
import { runApprovedDeployRequest } from "@/lib/approvals-run"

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

function healRequest(overrides: Partial<DeployRequest> = {}): DeployRequest {
  return {
    id: 77,
    project_id: 10,
    config_id: 20,
    deployment_type: "aep",
    status: "approved",
    action: "heal",
    payload: {
      deploy_all_goals: false,
      row_keys: ["https://example.com::row1"],
      scenario_ids: ["aep_dropdown_tracking"],
      categories: ["Selection Interactions"],
      issue_types: ["Selection"],
      audit_type: "aep_websdk",
      heal_rows: [{ scenario_id: "aep_dropdown_tracking", row_key: "row1" }],
      publish_environment: "staging",
      original_audit_id: 42,
      heal_url: "https://example.com/page",
    },
    payload_summary: null,
    runnable: true,
    run_status: null,
    run_completed_at: null,
    run_error: null,
    requested_by_user_id: 2,
    requested_by_email: "editor@example.com",
    requested_by_role: "editor",
    reviewed_by_user_id: 1,
    reviewed_by_email: "admin@example.com",
    review_comment: null,
    implementation_id: null,
    available_actions: [],
    created_at: "2026-07-11T10:00:00+00:00",
    updated_at: "2026-07-11T10:05:00+00:00",
    ...overrides,
  }
}

describe("runApprovedDeployRequest characterization", () => {
  it("replays heal with deploy_request_id and no preview fingerprint by default", async () => {
    const calls = installFetchRecorder([
      { status: 200, body: { implementation_id: "aep_impl_20_1", config_id: 20, status: "started" } },
    ])

    const result = await runApprovedDeployRequest(healRequest())

    expect(result.implementationId).toBe("aep_impl_20_1")
    expect(calls).toHaveLength(1)
    expect(calls[0].url).toContain("/aep/trigger-implementation")
    expect(calls[0].body.deploy_request_id).toBe(77)
    expect(calls[0].body.preview_fingerprint).toBeUndefined()
    expect(calls[0].body.scenario_ids).toEqual(["aep_dropdown_tracking"])
    expect(calls[0].body.heal_url).toBe("https://example.com/page")
  })

  it("rejects non-runnable legacy requests without calling the trigger", async () => {
    const calls = installFetchRecorder([])
    await expect(
      runApprovedDeployRequest(healRequest({ runnable: false, action: null as unknown as string }))
    ).rejects.toThrow(/predates the approval gate/)
    expect(calls).toHaveLength(0)
  })

  it("forwards selected Adobe event scenarios when running an approved rollback", async () => {
    const calls = installFetchRecorder([
      {
        status: 200,
        body: {
          implementation_id: "adobe_impl_20_1",
          status: "completed",
          adobe_rollback_status: "completed",
          partial: true,
          errors: [],
        },
      },
    ])
    const request = healRequest({
      action: "rollback",
      deployment_type: "adobe",
      payload: {
        implementation_id: "adobe_impl_20_1",
        scenario_ids: ["cta_tracking"],
      },
    })

    await runApprovedDeployRequest(request)

    expect(calls).toHaveLength(1)
    expect(calls[0].url).toContain("/adobe/rollback")
    expect(calls[0].body.scenario_ids).toEqual(["cta_tracking"])
    expect(calls[0].body.deploy_request_id).toBe(77)
  })
})

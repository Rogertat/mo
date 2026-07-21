/**
 * Regression: the admin's DIRECT heal/rollback path (audit results page) must be
 * able to answer the D4 session-credentials gate.
 *
 * The bug: heal/rollback go through raw `fetch` helpers that threw a bare `Error`,
 * so a backend 428 ("Adobe credentials required — enter them for this session")
 * was indistinguishable from any other failure. `isCredentialsRequiredError`
 * returned false, the credentials dialog never opened, and the admin was left
 * with an error banner and nowhere to type the credentials — the direct-deploy
 * path was unusable after every login or backend restart.
 *
 * The contract these tests lock in: those helpers throw `ApiError` carrying the
 * HTTP status, so a 428 is recognisable (and a genuine failure still is not).
 */
// The heal service pulls server actions transitively; they are irrelevant to the
// rollback fetch paths under test and carry Vite-only syntax jest cannot parse.
jest.mock("@/app/actions", () => ({
  saveProjectCompleteDetailsAction: jest.fn(),
  getKpiRelationships: jest.fn(),
}))

import { ApiError } from "@/lib/api-config"
import { isCredentialsRequiredError } from "@/lib/api/approvals-api"
import {
  cancelAdobeAutoHealRollback,
  rollbackAdobeAutoHealDeploy,
  rollbackAepAutoHealDeploy,
} from "@/lib/audit-auto-heal-service"

const CREDENTIALS_REQUIRED_DETAIL =
  "Adobe credentials required — enter them for this session to run heals or rollbacks"

function mockFetchOnce(status: number, body: Record<string, unknown>) {
  global.fetch = jest.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }) as unknown as typeof fetch
}

describe("isCredentialsRequiredError", () => {
  it("recognises a 428 ApiError", () => {
    expect(
      isCredentialsRequiredError(new ApiError(CREDENTIALS_REQUIRED_DETAIL, 428))
    ).toBe(true)
  })

  it("ignores other failures and bare Errors", () => {
    expect(isCredentialsRequiredError(new ApiError("Server exploded", 500))).toBe(false)
    expect(isCredentialsRequiredError(new Error(CREDENTIALS_REQUIRED_DETAIL))).toBe(false)
  })
})

describe("AEP Web SDK rollback", () => {
  it("throws a 428 ApiError the credentials dialog can act on", async () => {
    mockFetchOnce(428, { detail: CREDENTIALS_REQUIRED_DETAIL })

    const err = await rollbackAepAutoHealDeploy(396, 61, "aep_impl_61_1").catch((e) => e)

    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(428)
    expect(isCredentialsRequiredError(err)).toBe(true)
    expect((err as Error).message).toBe(CREDENTIALS_REQUIRED_DETAIL)
  })

  it("keeps a real failure out of the credentials flow", async () => {
    mockFetchOnce(500, { detail: "Lost connection to MySQL server during query" })

    const err = await rollbackAepAutoHealDeploy(396, 61, "aep_impl_61_1").catch((e) => e)

    expect(isCredentialsRequiredError(err)).toBe(false)
    expect((err as ApiError).status).toBe(500)
  })
})

describe("Adobe Launch rollback", () => {
  it("throws a 428 ApiError the credentials dialog can act on", async () => {
    mockFetchOnce(428, { detail: CREDENTIALS_REQUIRED_DETAIL })

    const err = await rollbackAdobeAutoHealDeploy(396, 61, "impl_1").catch((e) => e)

    expect(isCredentialsRequiredError(err)).toBe(true)
    expect((err as ApiError).status).toBe(428)
  })

  it("requests cancellation for the active rollback implementation", async () => {
    mockFetchOnce(202, { status: "cancel_requested" })

    const result = await cancelAdobeAutoHealRollback("impl active/1")

    expect(result.status).toBe("cancel_requested")
    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/adobe/rollback/impl%20active%2F1/cancel"),
      expect.objectContaining({ method: "POST" })
    )
  })
})

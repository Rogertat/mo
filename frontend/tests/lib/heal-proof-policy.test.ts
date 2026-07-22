/**
 * Release 5 — heal proof policy (frontend rollout flags).
 */
import {
  shouldRequestHealProofFromEnv,
  type HealProofPlatform,
} from "@/lib/heal-proof-policy-core"

describe("heal-proof-policy-core", () => {
  const env: Record<string, string | undefined> = {}

  afterEach(() => {
    Object.keys(env).forEach((key) => delete env[key])
  })

  it("returns false when master switch is off", () => {
    env.VITE_LAUNCH_HEAL_PROOF_ENABLED = "true"
    expect(shouldRequestHealProofFromEnv(env, "adobe_launch")).toBe(false)
  })

  it("returns true for Launch when master and platform flags are on", () => {
    env.VITE_HEAL_PROOF_ENABLED = "true"
    env.VITE_LAUNCH_HEAL_PROOF_ENABLED = "true"
    expect(shouldRequestHealProofFromEnv(env, "adobe_launch")).toBe(true)
  })

  it("gates GTM and AEP independently", () => {
    env.VITE_HEAL_PROOF_ENABLED = "true"
    env.VITE_GTM_HEAL_PROOF_ENABLED = "true"
    env.VITE_AEP_HEAL_PROOF_ENABLED = "false"
    expect(shouldRequestHealProofFromEnv(env, "gtm" as HealProofPlatform)).toBe(true)
    expect(shouldRequestHealProofFromEnv(env, "aep_websdk")).toBe(false)
  })
})

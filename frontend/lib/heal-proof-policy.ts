/**
 * Release 5 — derive heal proof intent from rollout flags (not hardcoded false).
 */
import {
  shouldRequestHealProofFromEnv,
  type HealProofPlatform,
} from "@/lib/heal-proof-policy-core"

export type { HealProofPlatform }

/** True when the client should request runtime proof for this platform heal. */
export function shouldRequestHealProof(platform: HealProofPlatform): boolean {
  const runtimeEnv =
    typeof window !== "undefined"
      ? ((window as Window & { __ENV__?: Record<string, string> }).__ENV__ ?? {})
      : {}
  return shouldRequestHealProofFromEnv(
    {
      ...(import.meta.env as Record<string, string | undefined>),
      ...runtimeEnv,
    },
    platform
  )
}

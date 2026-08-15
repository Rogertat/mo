/**
 * Pure heal proof policy — testable without Vite import.meta.env.
 */

export type HealProofPlatform = "adobe_launch" | "gtm" | "aep_websdk"

function envFlag(env: Record<string, string | undefined>, name: string, defaultValue = false): boolean {
  const raw = env[name]?.trim().toLowerCase()
  if (!raw) return defaultValue
  return raw === "1" || raw === "true" || raw === "yes" || raw === "on"
}

/** True when env flags request runtime proof for this platform heal. */
export function shouldRequestHealProofFromEnv(
  env: Record<string, string | undefined>,
  platform: HealProofPlatform
): boolean {
  if (!envFlag(env, "VITE_HEAL_PROOF_ENABLED", false)) return false
  switch (platform) {
    case "adobe_launch":
      return envFlag(env, "VITE_LAUNCH_HEAL_PROOF_ENABLED", false)
    case "gtm":
      return envFlag(env, "VITE_GTM_HEAL_PROOF_ENABLED", false)
    case "aep_websdk":
      return envFlag(env, "VITE_AEP_HEAL_PROOF_ENABLED", false)
    default:
      return false
  }
}

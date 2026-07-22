import type { HealProofPlatform } from "@/lib/heal-proof-policy-core"

/** Jest default — proof off unless a test overrides this mock. */
export function shouldRequestHealProof(_platform: HealProofPlatform): boolean {
  return false
}

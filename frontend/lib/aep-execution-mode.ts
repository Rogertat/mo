/** Release 8 — canonical live vs simulated AEP execution mode. */

export type AepExecutionMode = "live" | "simulated"

export function normalizeAepExecutionMode(mode?: string | null): AepExecutionMode | undefined {
  const normalized = String(mode ?? "").trim().toLowerCase()
  if (normalized === "live") return "live"
  if (normalized === "simulated" || normalized === "mock") return "simulated"
  return undefined
}

export function isSimulatedAepMode(mode?: string | null): boolean {
  return normalizeAepExecutionMode(mode) === "simulated"
}

export const AEP_SIMULATED_BANNER_TITLE = "Simulated AEP environment"
export const AEP_SIMULATED_BANNER_MESSAGE =
  "Adobe Experience Platform steps run in simulated mode in this environment. " +
  "Tags/Reactor writes may still be live — review the preview before confirming."

export function aepSimulatedBanner(mode?: string | null): {
  title: string
  message: string
} | null {
  if (!isSimulatedAepMode(mode)) return null
  return { title: AEP_SIMULATED_BANNER_TITLE, message: AEP_SIMULATED_BANNER_MESSAGE }
}

export function aepLiveBindingBlockedReason(preview?: {
  live_binding_blocked?: boolean
  datastream_binding?: { live_required_error?: string }
} | null): string | null {
  if (!preview) return null
  const fromBinding = String(preview.datastream_binding?.live_required_error ?? "").trim()
  if (fromBinding) return fromBinding
  if (preview.live_binding_blocked) {
    return "Live datastream binding is required but AEP Platform access is simulated."
  }
  return null
}

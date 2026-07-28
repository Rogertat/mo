/**
 * User-facing platform labels. Internal IDs (adobe_launch, aep_launch_hosted, …)
 * remain in API payloads; use these helpers for UI and log-aligned display.
 */

export const PLATFORM_DISPLAY_LABELS: Record<string, string> = {
  aep: "AEP",
  aep_websdk: "AEP",
  launch: "Adobe Launch",
  adobe_launch: "Adobe Launch",
  gtm: "GTM",
}

const AEP_INTERNAL = new Set([
  "aep",
  "aep_websdk",
  "aep_launch_hosted",
  "aep_standalone",
])
const LAUNCH_INTERNAL = new Set(["adobe_launch", "adobe_dtm", "launch"])
const GTM_INTERNAL = new Set(["gtm", "google_tag_manager"])

function normalizeAuditContext(raw: string | null | undefined): string | null {
  const value = String(raw || "").trim().toLowerCase().replace(/-/g, "_")
  if (!value) return null
  if (AEP_INTERNAL.has(value)) return "aep"
  if (GTM_INTERNAL.has(value)) return "gtm"
  if (LAUNCH_INTERNAL.has(value)) return "launch"
  return value
}

export function platformsForUserDisplay(
  platforms: readonly string[],
  auditContext?: string | null
): string[] {
  const raw = new Set(
    platforms
      .map((p) => String(p || "").trim().toLowerCase())
      .filter(Boolean)
  )
  const ctx = normalizeAuditContext(auditContext)
  const isAepContext = ctx === "aep" || [...raw].some((p) => AEP_INTERNAL.has(p))

  const display = new Set<string>()
  for (const platform of raw) {
    if (AEP_INTERNAL.has(platform)) {
      display.add("aep")
    } else if (LAUNCH_INTERNAL.has(platform) && isAepContext) {
      display.add("aep")
    } else if (LAUNCH_INTERNAL.has(platform)) {
      display.add("launch")
    } else if (GTM_INTERNAL.has(platform)) {
      display.add("gtm")
    } else {
      display.add(platform)
    }
  }

  const order: Record<string, number> = { aep: 0, launch: 1, gtm: 2 }
  return [...display].sort(
    (a, b) => (order[a] ?? 99) - (order[b] ?? 99) || a.localeCompare(b)
  )
}

export function platformDisplayLabel(platformKey: string): string {
  const key = String(platformKey || "").trim().toLowerCase()
  return PLATFORM_DISPLAY_LABELS[key] || key || "unknown"
}

export function parserPlatformLabel(parserPlatform: string | null | undefined): string {
  const key = String(parserPlatform || "launch").trim().toLowerCase()
  if (key === "aep") return "AEP"
  if (key === "gtm") return "GTM"
  if (key === "launch") return "Adobe Launch"
  return platformDisplayLabel(key)
}

export function readTagScanPlatform(
  audit: { technical_details?: Record<string, unknown> | null } | null | undefined
): string {
  const technical = audit?.technical_details
  if (!technical || typeof technical !== "object") return "launch"
  const tagScan = technical.tag_scan
  if (!tagScan || typeof tagScan !== "object") return "launch"
  const mapping = (tagScan as Record<string, unknown>).mapping
  if (!mapping || typeof mapping !== "object") return "launch"
  const platform = (mapping as Record<string, unknown>).platform
  return typeof platform === "string" && platform.trim() ? platform.trim() : "launch"
}

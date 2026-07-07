import type { QuickScanResponse } from "@/lib/audit-api"

/** Match backend quick_scan detection: Launch/alloy + Edge /interact or /ee. */
export function isAepWebSdkDetectedFromScan(scanResults: QuickScanResponse): boolean {
  if (scanResults.websdk_detected) return true

  const js = scanResults.js_objects
  const hasLaunchOrAlloy =
    !!scanResults.launch_container_detected ||
    !!js?.hasSatellite ||
    !!js?.hasAlloy
  const hasInteractEe = (scanResults.websdk_edge_requests?.length ?? 0) > 0

  return hasLaunchOrAlloy && hasInteractEe
}

export type DetectedToolOption = { id: string; label: string; value: string }

export type DetectedToolsResult = {
  hasTealium: boolean
  hasLaunch: boolean
  hasWebSdk: boolean
  hasGtm: boolean
  hasGa: boolean
  count: number
  tools: DetectedToolOption[]
}

/**
 * Derives distinct analytics tools from a quick scan (same rules as ScanResultStep).
 */
export function getDetectedTools(scanResults: QuickScanResponse): DetectedToolsResult {
  const hasTealium = !!scanResults.tealium_detected || !!scanResults.js_objects?.hasUtag
  const hasLaunch = !!scanResults.launch_container_detected || !!scanResults.js_objects?.hasSatellite
  const hasWebSdk = isAepWebSdkDetectedFromScan(scanResults)
  const hasGtm =
    !!scanResults.gtm_detected ||
    !!scanResults.js_objects?.hasDataLayer ||
    !!scanResults.js_objects?.hasGoogleTagManager
  const hasGa = !!scanResults.ga_detected || !!scanResults.js_objects?.hasGtag

  const tools: DetectedToolOption[] = []
  if (hasTealium) tools.push({ id: "tealium", label: "Tealium iQ", value: "Tealium iQ" })
  if (hasLaunch) tools.push({ id: "launch", label: "Adobe Launch", value: "Adobe Analytics" })
  if (hasWebSdk) tools.push({ id: "websdk", label: "AEP", value: "Adobe Experience Platform Web SDK" })
  if (hasGtm && hasGa) {
    tools.push({
      id: "google-stack",
      label: "Google Tag Manager / Google Analytics",
      value: "Google Tag Manager",
    })
  } else {
    if (hasGtm) tools.push({ id: "gtm", label: "Google Tag Manager", value: "Google Tag Manager" })
    if (hasGa) tools.push({ id: "ga", label: "Google Analytics", value: "Google Analytics" })
  }

  return {
    hasTealium,
    hasLaunch,
    hasWebSdk,
    hasGtm,
    hasGa,
    count: tools.length,
    tools,
  }
}

export type DetectedAuditTypeKey = "adobe_launch" | "aep_websdk" | "gtm"

export const DETECTED_AUDIT_TYPES_STORAGE_KEY = "detected_audit_types_by_project"

/** Comma-joined tool values for the project's detected-tools field. */
export function resolveDetectedToolsString(scanResults: QuickScanResponse): string {
  const detected = getDetectedTools(scanResults)
  return detected.count > 0
    ? detected.tools.map((tool) => tool.value).join(", ")
    : "No analytics implemented"
}

/** Audit-type keys (adobe_launch / aep_websdk / gtm) derived from a quick scan. */
export function detectedAuditTypeKeys(scanResults: QuickScanResponse): DetectedAuditTypeKey[] {
  const detected = getDetectedTools(scanResults)
  const keys: DetectedAuditTypeKey[] = []
  if (detected.hasLaunch) keys.push("adobe_launch")
  if (detected.hasWebSdk) keys.push("aep_websdk")
  if (detected.hasGtm) keys.push("gtm")
  return keys
}

/**
 * Persists a project's freshly scanned audit types to localStorage and notifies listeners
 * (dashboard tables re-read on the event). Keeps the previous entry when the scan found
 * nothing, so a blocked/failed page never wipes a known-good detection.
 */
export function persistDetectedAuditTypesForProject(
  projectId: number,
  scanResults: QuickScanResponse
): void {
  if (!projectId) return
  try {
    const detected = detectedAuditTypeKeys(scanResults)
    if (detected.length === 0) return
    const existingRaw = localStorage.getItem(DETECTED_AUDIT_TYPES_STORAGE_KEY)
    const parsed = existingRaw ? JSON.parse(existingRaw) : {}
    const existing = parsed && typeof parsed === "object" ? parsed : {}
    existing[String(projectId)] = Array.from(new Set(detected))
    localStorage.setItem(DETECTED_AUDIT_TYPES_STORAGE_KEY, JSON.stringify(existing))
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("detected_audit_types_updated"))
    }
  } catch (err) {
    console.warn("Could not persist detected audit types:", err)
  }
}

const AEP_WEB_SDK_LABEL_PATTERN =
  /experience platform web sdk|aep web sdk|(^|[^a-z])aep([^a-z]|$)/i

/** True when any source — audit-type keys or display strings — indicates AEP Web SDK. */
export function anySourceIndicatesAepWebSdk(
  typeLists: Array<readonly string[] | undefined | null>,
  labels: Array<string | undefined | null>
): boolean {
  for (const list of typeLists) {
    if ((list || []).some((t) => String(t || "").trim().toLowerCase() === "aep_websdk")) {
      return true
    }
  }
  for (const label of labels) {
    if (label && AEP_WEB_SDK_LABEL_PATTERN.test(String(label))) return true
  }
  return false
}

/**
 * Appends "AEP Web SDK" to a detected-tools label unless it already mentions AEP.
 * A stale first-hit source (old scan, old audit group) must never hide a detected AEP.
 */
export function appendAepWebSdkToLabel(label: string): string {
  const base = String(label || "").trim()
  if (!base || /not specified|no analytics implemented/i.test(base)) return "AEP Web SDK"
  if (AEP_WEB_SDK_LABEL_PATTERN.test(base)) return base
  const separator = base.includes(",") ? ", " : " + "
  return `${base}${separator}AEP Web SDK`
}

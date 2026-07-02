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

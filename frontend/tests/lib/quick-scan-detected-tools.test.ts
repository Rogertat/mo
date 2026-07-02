import type { QuickScanResponse } from "@/lib/audit-api"
import {
  getDetectedTools,
  isAepWebSdkDetectedFromScan,
} from "@/lib/quick-scan-detected-tools"

function baseScan(overrides: Partial<QuickScanResponse> = {}): QuickScanResponse {
  return {
    success: true,
    url: "https://example.com",
    adobe_beacons_detected: false,
    launch_container_detected: false,
    rsids_found: [],
    beacon_count: 0,
    websdk_detected: false,
    websdk_edge_requests: [],
    tealium_detected: false,
    tealium_requests: [],
    gtm_detected: false,
    gtm_requests: [],
    ga_detected: false,
    ga_requests: [],
    scan_duration_seconds: 1,
    scan_duration_formatted: "1s",
    js_objects: {
      hasS: false,
      hasSatellite: false,
      hasAppMeasurement: false,
      hasAlloy: false,
      hasUtag: false,
      hasDataLayer: false,
      hasGoogleTagManager: false,
      hasGtag: false,
    },
    ...overrides,
  }
}

describe("isAepWebSdkDetectedFromScan", () => {
  it("returns true when backend websdk_detected flag is set", () => {
    expect(isAepWebSdkDetectedFromScan(baseScan({ websdk_detected: true }))).toBe(true)
  })

  it("requires Launch/alloy and edge requests when flag is absent", () => {
    expect(
      isAepWebSdkDetectedFromScan(
        baseScan({
          js_objects: { hasAlloy: true },
          websdk_edge_requests: ["https://smetrics.example.com/ee/v1/interact"],
        })
      )
    ).toBe(true)
  })

  it("does not treat window.alloy alone as AEP", () => {
    expect(
      isAepWebSdkDetectedFromScan(
        baseScan({
          js_objects: { hasAlloy: true },
        })
      )
    ).toBe(false)
  })
})

describe("getDetectedTools", () => {
  it("includes AEP when Launch and edge traffic are present", () => {
    const result = getDetectedTools(
      baseScan({
        launch_container_detected: true,
        websdk_edge_requests: ["https://smetrics.example.com/ee/v1/interact"],
      })
    )

    expect(result.hasWebSdk).toBe(true)
    expect(result.tools.map((t) => t.id)).toContain("websdk")
  })

  it("includes Adobe Analytics and AEP as separate tools when both apply", () => {
    const result = getDetectedTools(
      baseScan({
        launch_container_detected: true,
        gtm_detected: true,
        websdk_detected: true,
      })
    )

    expect(result.tools.map((t) => t.id)).toEqual(
      expect.arrayContaining(["launch", "websdk", "gtm"])
    )
  })
})

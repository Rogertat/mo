import type { QuickScanResponse } from "@/lib/audit-api"
import {
  anySourceIndicatesAepWebSdk,
  appendAepWebSdkToLabel,
  DETECTED_AUDIT_TYPES_STORAGE_KEY,
  detectedAuditTypeKeys,
  getDetectedTools,
  isAepWebSdkDetectedFromScan,
  persistDetectedAuditTypesForProject,
  resolveDetectedToolsString,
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

const scan = (overrides: Record<string, unknown>) => overrides as any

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

describe("getDetectedTools — AEP Web SDK mapping", () => {
  it("maps websdk_detected to the AEP tool", () => {
    const result = getDetectedTools(scan({ websdk_detected: true }))
    expect(result.hasWebSdk).toBe(true)
    expect(result.tools.map((t) => t.value)).toContain("Adobe Experience Platform Web SDK")
  })

  it("maps js_objects.hasAlloy to the AEP tool when edge traffic is present", () => {
    const result = getDetectedTools(
      baseScan({
        launch_container_detected: true,
        websdk_edge_requests: ["https://smetrics.example.com/ee/v1/interact"],
      })
    )
    expect(result.hasWebSdk).toBe(true)
  })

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

describe("getDetectedTools — GTM signal rules", () => {
  it("does not treat window.dataLayer alone as GTM", () => {
    const result = getDetectedTools(
      baseScan({ js_objects: { hasDataLayer: true } as any })
    )
    expect(result.hasGtm).toBe(false)
    expect(result.tools).toEqual([])
  })

  it("detects GTM from the google_tag_manager global", () => {
    const result = getDetectedTools(
      baseScan({ js_objects: { hasGoogleTagManager: true } as any })
    )
    expect(result.hasGtm).toBe(true)
  })

  it("maps a GA4 or Google-tag-only signal to the single GTM tool category", () => {
    const result = getDetectedTools(baseScan({ ga_detected: true }))
    expect(result.hasGa).toBe(true)
    expect(result.hasGtm).toBe(true)
    expect(result.tools).toEqual([
      {
        id: "gtm",
        label: "Google Tag Manager / Google Analytics",
        value: "Google Tag Manager",
      },
    ])
  })

  it("does not duplicate the Google tool when GTM and GA4 are both present", () => {
    const result = getDetectedTools(
      baseScan({ gtm_detected: true, ga_detected: true })
    )
    expect(result.tools).toHaveLength(1)
    expect(result.tools[0].id).toBe("gtm")
  })
})

describe("resolveDetectedToolsString", () => {
  it("joins all detected tool values incl. AEP", () => {
    const value = resolveDetectedToolsString(
      scan({ launch_container_detected: true, websdk_detected: true, gtm_detected: true })
    )
    expect(value).toBe(
      "Adobe Analytics, Adobe Experience Platform Web SDK, Google Tag Manager"
    )
  })

  it("falls back when nothing was detected", () => {
    expect(resolveDetectedToolsString(scan({}))).toBe("No analytics implemented")
  })
})

describe("detectedAuditTypeKeys", () => {
  it("returns audit-type keys for each detected tool", () => {
    expect(
      detectedAuditTypeKeys(
        scan({ launch_container_detected: true, websdk_detected: true, gtm_detected: true })
      )
    ).toEqual(["adobe_launch", "aep_websdk", "gtm"])
  })

  it("returns empty when nothing was detected", () => {
    expect(detectedAuditTypeKeys(scan({}))).toEqual([])
  })

  it("maps GA4-only detection to the gtm audit category", () => {
    expect(detectedAuditTypeKeys(baseScan({ ga_detected: true }))).toEqual(["gtm"])
    expect(
      detectedAuditTypeKeys(baseScan({ js_objects: { hasGtag: true } as any }))
    ).toEqual(["gtm"])
  })

  it("does not duplicate the gtm key when both GTM and GA4 are present", () => {
    expect(
      detectedAuditTypeKeys(baseScan({ gtm_detected: true, ga_detected: true }))
    ).toEqual(["gtm"])
  })
})

describe("persistDetectedAuditTypesForProject", () => {
  beforeEach(() => localStorage.clear())

  it("writes the project's detected types and dispatches the sync event", () => {
    const listener = jest.fn()
    window.addEventListener("detected_audit_types_updated", listener)
    persistDetectedAuditTypesForProject(42, scan({ websdk_detected: true, gtm_detected: true }))
    window.removeEventListener("detected_audit_types_updated", listener)

    const stored = JSON.parse(localStorage.getItem(DETECTED_AUDIT_TYPES_STORAGE_KEY) || "{}")
    expect(stored["42"]).toEqual(["aep_websdk", "gtm"])
    expect(listener).toHaveBeenCalled()
  })

  it("keeps the previous entry when the scan found nothing (blocked page safety)", () => {
    localStorage.setItem(
      DETECTED_AUDIT_TYPES_STORAGE_KEY,
      JSON.stringify({ "42": ["adobe_launch"] })
    )
    persistDetectedAuditTypesForProject(42, scan({}))
    const stored = JSON.parse(localStorage.getItem(DETECTED_AUDIT_TYPES_STORAGE_KEY) || "{}")
    expect(stored["42"]).toEqual(["adobe_launch"])
  })
})

describe("anySourceIndicatesAepWebSdk", () => {
  it("detects the aep_websdk audit-type key in any list", () => {
    expect(anySourceIndicatesAepWebSdk([["gtm"], ["aep_websdk"]], [])).toBe(true)
  })

  it("detects AEP in display strings", () => {
    expect(anySourceIndicatesAepWebSdk([], ["Adobe Experience Platform Web SDK"])).toBe(true)
    expect(anySourceIndicatesAepWebSdk([], ["AEP Web SDK"])).toBe(true)
    expect(anySourceIndicatesAepWebSdk([], ["aep_websdk"])).toBe(true)
    expect(anySourceIndicatesAepWebSdk([], ["AEP"])).toBe(true)
  })

  it("stays false for non-AEP sources", () => {
    expect(
      anySourceIndicatesAepWebSdk(
        [["gtm", "adobe_launch"], undefined],
        ["Adobe Analytics, Google Tag Manager", "Tealium iQ", undefined, ""]
      )
    ).toBe(false)
  })
})

describe("appendAepWebSdkToLabel", () => {
  it("appends with the label's own separator style", () => {
    expect(appendAepWebSdkToLabel("Google Tag Manager + Adobe Launch")).toBe(
      "Google Tag Manager + Adobe Launch + AEP Web SDK"
    )
    expect(appendAepWebSdkToLabel("Adobe Analytics, Google Tag Manager")).toBe(
      "Adobe Analytics, Google Tag Manager, AEP Web SDK"
    )
  })

  it("never double-appends", () => {
    expect(appendAepWebSdkToLabel("AEP Web SDK")).toBe("AEP Web SDK")
    expect(appendAepWebSdkToLabel("Adobe Experience Platform Web SDK")).toBe(
      "Adobe Experience Platform Web SDK"
    )
    expect(appendAepWebSdkToLabel("Adobe Launch + AEP Web SDK")).toBe(
      "Adobe Launch + AEP Web SDK"
    )
  })

  it("replaces empty/placeholder labels entirely", () => {
    expect(appendAepWebSdkToLabel("")).toBe("AEP Web SDK")
    expect(appendAepWebSdkToLabel("Not specified")).toBe("AEP Web SDK")
    expect(appendAepWebSdkToLabel("No analytics implemented")).toBe("AEP Web SDK")
  })
})

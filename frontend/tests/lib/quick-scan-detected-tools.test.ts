import {
  anySourceIndicatesAepWebSdk,
  appendAepWebSdkToLabel,
  DETECTED_AUDIT_TYPES_STORAGE_KEY,
  detectedAuditTypeKeys,
  getDetectedTools,
  persistDetectedAuditTypesForProject,
  resolveDetectedToolsString,
} from "@/lib/quick-scan-detected-tools"

const scan = (overrides: Record<string, unknown>) => overrides as any

describe("getDetectedTools — AEP Web SDK mapping", () => {
  it("maps websdk_detected to the AEP tool", () => {
    const result = getDetectedTools(scan({ websdk_detected: true }))
    expect(result.hasWebSdk).toBe(true)
    expect(result.tools.map((t) => t.value)).toContain("Adobe Experience Platform Web SDK")
  })

  it("maps js_objects.hasAlloy to the AEP tool", () => {
    const result = getDetectedTools(scan({ js_objects: { hasAlloy: true } }))
    expect(result.hasWebSdk).toBe(true)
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

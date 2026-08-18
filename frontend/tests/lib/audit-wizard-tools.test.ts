import { resolveAuditWizardDetectedToolIds } from "@/lib/audit-wizard-tools"

describe("resolveAuditWizardDetectedToolIds", () => {
  it("detects AEP Web SDK from quick scan detected tools string", () => {
    const detected = resolveAuditWizardDetectedToolIds({
      detectedToolsRaw:
        "Google Tag Manager, Adobe Analytics, Adobe Experience Platform Web SDK",
    })

    expect(detected.has("gtm")).toBe(true)
    expect(detected.has("adobe_analytics")).toBe(true)
    expect(detected.has("aep_websdk")).toBe(true)
  })

  it("detects AEP from experience platform alias without alloy in the string", () => {
    const detected = resolveAuditWizardDetectedToolIds({
      detectedToolsRaw: "Adobe Experience Platform Web SDK",
    })

    expect(detected.has("aep_websdk")).toBe(true)
    expect(detected.has("adobe_analytics")).toBe(false)
  })

  it("does not treat allowed audit types as detected tools", () => {
    const detected = resolveAuditWizardDetectedToolIds({
      allowedAuditTypes: ["adobe_launch", "aep_websdk", "gtm"],
      detectedToolsRaw: "Adobe Analytics, Google Tag Manager",
    })

    expect(Array.from(detected)).toEqual(["gtm", "adobe_analytics"])
    expect(detected.has("aep_websdk")).toBe(false)
  })

  it("returns no detected tools when only availability is provided", () => {
    const detected = resolveAuditWizardDetectedToolIds({
      allowedAuditTypes: ["adobe_launch", "aep_websdk", "gtm"],
    })

    expect(detected.size).toBe(0)
  })

  it("does not filter scan-detected tools when allowed audit types are narrower", () => {
    const detected = resolveAuditWizardDetectedToolIds({
      allowedAuditTypes: ["adobe_launch"],
      detectedToolsRaw:
        "Google Tag Manager, Adobe Analytics, Adobe Experience Platform Web SDK",
    })

    expect(detected.has("gtm")).toBe(true)
    expect(detected.has("adobe_analytics")).toBe(true)
    expect(detected.has("aep_websdk")).toBe(true)
  })
})

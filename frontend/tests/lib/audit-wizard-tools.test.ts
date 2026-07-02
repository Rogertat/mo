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
})

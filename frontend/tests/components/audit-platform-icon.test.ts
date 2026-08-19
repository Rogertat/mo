import { wizardToolForAuditType } from "@/components/ui/audit-platform-icon"

describe("audit-platform-icon", () => {
  it("resolves AEP display-name aliases", () => {
    expect(wizardToolForAuditType("Adobe Experience Platform Web SDK")?.iconLabel).toBe("AEP")
    expect(wizardToolForAuditType("AEP Web SDK")?.iconLabel).toBe("AEP")
    expect(wizardToolForAuditType("aep_websdk")?.iconLabel).toBe("AEP")
  })
})

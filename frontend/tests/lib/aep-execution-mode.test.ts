import {
  aepLiveBindingBlockedReason,
  aepSimulatedBanner,
  isSimulatedAepMode,
  normalizeAepExecutionMode,
} from "@/lib/aep-execution-mode"
import {
  aepDirectApplyBlockedReason,
  isAepConfirmApplyDisabled,
} from "@/lib/aep-heal-preview-gate"

describe("aep-execution-mode", () => {
  it("normalizes live and simulated aliases", () => {
    expect(normalizeAepExecutionMode("live")).toBe("live")
    expect(normalizeAepExecutionMode("simulated")).toBe("simulated")
    expect(normalizeAepExecutionMode("mock")).toBe("simulated")
  })

  it("returns simulated banner copy only for simulated mode", () => {
    expect(aepSimulatedBanner("live")).toBeNull()
    expect(aepSimulatedBanner("simulated")?.title).toMatch(/Simulated/i)
  })

  it("surfaces live binding block reason from preview", () => {
    const reason = aepLiveBindingBlockedReason({
      live_binding_blocked: true,
      datastream_binding: { live_required_error: "Connect live AEP first." },
    })
    expect(reason).toBe("Connect live AEP first.")
  })
})

describe("aep-heal-preview-gate (Release 8)", () => {
  it("blocks confirm when live binding is required but simulated", () => {
    const preview = {
      nothing_to_do: false,
      live_binding_blocked: true,
      datastream_binding: { live_required_error: "simulated binding blocked" },
    }
    expect(aepDirectApplyBlockedReason({ preview })).toMatch(/simulated binding blocked/i)
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: false,
        preview,
      })
    ).toBe(true)
  })

  it("permits confirm for live preview with work to do", () => {
    const preview = { nothing_to_do: false, mode: "live" as const }
    expect(isSimulatedAepMode(preview.mode)).toBe(false)
    expect(
      isAepConfirmApplyDisabled({
        deploying: false,
        isEditor: false,
        loading: false,
        preview,
      })
    ).toBe(false)
  })
})

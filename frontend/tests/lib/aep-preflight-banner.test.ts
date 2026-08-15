import {
  AEP_NOT_CONNECTED_TITLE,
  deployBannerState,
  isAepConnected,
} from "@/lib/aep-preflight-banner"
import type { ImplementationStep } from "@/lib/api/autotag-api"

function step(overrides: Partial<ImplementationStep> = {}): ImplementationStep {
  return {
    id: "schema",
    name: "Create Schema",
    description: "",
    status: "completed",
    started_at: null,
    completed_at: null,
    ...overrides,
  }
}

describe("isAepConnected", () => {
  it("returns undefined with no preflight", () => {
    expect(isAepConnected(undefined)).toBeUndefined()
    expect(isAepConnected(null)).toBeUndefined()
  })

  it("uses aep_ready when present", () => {
    expect(isAepConnected({ aep_ready: true })).toBe(true)
    expect(isAepConnected({ aep_ready: false })).toBe(false)
  })

  it("falls back to platform + sandbox", () => {
    expect(isAepConnected({ platform: true, sandbox: true })).toBe(true)
    expect(isAepConnected({ platform: true, sandbox: false })).toBe(false)
    expect(isAepConnected({ platform: false })).toBe(false)
  })
})

describe("deployBannerState", () => {
  it("shows the warning banner when preflight reports AEP not entitled", () => {
    const banner = deployBannerState({ aep_ready: false })
    expect(banner.show).toBe(true)
    expect(banner.variant).toBe("warning")
    expect(banner.title).toBe(AEP_NOT_CONNECTED_TITLE)
    expect(banner.message).toMatch(/simulated/i)
  })

  it("hides the banner once AEP is connected (entitled)", () => {
    const banner = deployBannerState({ aep_ready: true })
    expect(banner.show).toBe(false)
    expect(banner.variant).toBe("success")
  })

  it("hides when platform connected but sandbox flag absent", () => {
    expect(deployBannerState({ platform: true, sandbox: true }).show).toBe(false)
  })

  it("infers simulated state from mock deploy steps when no preflight", () => {
    const steps = [
      step({ id: "auth", result: undefined }),
      step({ id: "schema", result: { mock: true } }),
    ]
    const banner = deployBannerState(undefined, steps)
    expect(banner.show).toBe(true)
    expect(banner.title).toBe(AEP_NOT_CONNECTED_TITLE)
  })

  it("does not show when no preflight and no mock steps", () => {
    const steps = [step({ id: "auth", status: "completed" })]
    expect(deployBannerState(undefined, steps).show).toBe(false)
    expect(deployBannerState(undefined, []).show).toBe(false)
    expect(deployBannerState(undefined, null).show).toBe(false)
  })

  it("preflight signal wins over step inference", () => {
    // Steps look simulated, but preflight says connected -> no banner.
    const steps = [step({ id: "schema", result: { mock: true } })]
    expect(deployBannerState({ aep_ready: true }, steps).show).toBe(false)
  })
})

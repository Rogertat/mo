import {
  parserPlatformLabel,
  platformsForUserDisplay,
  platformDisplayLabel,
} from "../../lib/platform-display"

describe("platform-display", () => {
  it("collapses adobe_launch to aep under AEP audit context", () => {
    expect(platformsForUserDisplay(["adobe_launch", "gtm"], "aep")).toEqual(["aep", "gtm"])
  })

  it("keeps launch separate without AEP context", () => {
    expect(platformsForUserDisplay(["adobe_launch", "gtm"], "launch")).toEqual([
      "launch",
      "gtm",
    ])
  })

  it("labels AEP parser platform", () => {
    expect(parserPlatformLabel("aep")).toBe("AEP")
    expect(platformDisplayLabel("aep")).toBe("AEP")
  })
})

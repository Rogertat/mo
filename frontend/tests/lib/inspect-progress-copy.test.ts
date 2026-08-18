import { describe, expect, it } from "@jest/globals"
import {
  INSPECT_PROGRESS_COPY,
  formatInspectProgressPercent,
  formatInspectTargetUrl,
  inspectStatusLine,
  pageCountPhrase,
  shortInspectPlatformLabel,
  trackingKindLogLine,
} from "@/lib/inspect-progress-copy"

describe("inspect-progress-copy", () => {
  it("never returns Initializing, Auditing, or Processing", () => {
    const samples = [
      inspectStatusLine({ progress: 0, elapsedMs: 500, platformShort: "GTM" }),
      inspectStatusLine({ progress: 12, elapsedMs: 12_000, completedPages: 0, totalPages: 3 }),
      inspectStatusLine({
        progress: 40,
        completedPages: 0,
        totalPages: 3,
        inProgressPages: 1,
        currentPage: 1,
        elapsedMs: 20_000,
      }),
      inspectStatusLine({
        progress: 55,
        completedPages: 1,
        totalPages: 3,
        inProgressPages: 0,
      }),
      inspectStatusLine({ progress: 92, completedPages: 3, totalPages: 3, pageCountKnown: true }),
      inspectStatusLine({ isComplete: true }),
      inspectStatusLine({ isCancelled: true }),
    ]
    for (const line of samples) {
      expect(line).not.toMatch(/Initializing|Auditing|Processing/i)
    }
  })

  it("maps the inspect story beats", () => {
    expect(
      inspectStatusLine({ progress: 3, elapsedMs: 400, platformShort: "GTM" })
    ).toBe("You started an inspect — opening the site and preparing GTM.")
    expect(
      inspectStatusLine({ progress: 10, elapsedMs: 12_000, completedPages: 0, totalPages: 2 })
    ).toBe(INSPECT_PROGRESS_COPY.connecting)
    expect(
      inspectStatusLine({
        progress: 40,
        completedPages: 0,
        totalPages: 4,
        inProgressPages: 1,
        currentPage: 2,
        elapsedMs: 20_000,
      })
    ).toBe("Checking page 2 of 4 — clicks, forms, and page load")
    expect(
      inspectStatusLine({
        progress: 50,
        completedPages: 2,
        totalPages: 4,
        inProgressPages: 0,
      })
    ).toBe("Page 2 done. Moving to the next URL.")
    expect(
      inspectStatusLine({
        progress: 92,
        completedPages: 4,
        totalPages: 4,
        pageCountKnown: true,
      })
    ).toBe(INSPECT_PROGRESS_COPY.wrappingUp)
    expect(inspectStatusLine({ isComplete: true })).toBe(INSPECT_PROGRESS_COPY.done)
    expect(inspectStatusLine({ isCancelled: true })).toBe(INSPECT_PROGRESS_COPY.stopped)
  })

  it("formats percent, page counts, platform, and tracking kinds", () => {
    expect(formatInspectProgressPercent(27.4)).toBe("27%")
    expect(formatInspectProgressPercent(150)).toBe("100%")
    expect(pageCountPhrase(1)).toBe("1 page")
    expect(pageCountPhrase(5)).toBe("5 pages")
    expect(pageCountPhrase(0)).toBe("0 pages")
    expect(shortInspectPlatformLabel("gtm")).toBe("GTM")
    expect(shortInspectPlatformLabel("aep_websdk")).toBe("AEP")
    expect(shortInspectPlatformLabel(null)).toBe("the site")
    expect(trackingKindLogLine("Page Load")).toBe("Checking page-load tracking")
    expect(trackingKindLogLine("Click interactions")).toBe("Checking click tracking")
    expect(trackingKindLogLine("form submit")).toBe("Checking form tracking")
    expect(trackingKindLogLine("scroll depth")).toBe("Checking scroll tracking")
    expect(trackingKindLogLine("")).toBe("Checking tracking tracking")
    expect(formatInspectTargetUrl("https://www.citibank.com/online-banking")).toBe(
      "citibank.com/online-banking"
    )
    expect(formatInspectTargetUrl("https://example.com/")).toBe("example.com")
    expect(formatInspectTargetUrl("")).toBe("")
    expect(formatInspectTargetUrl("not-a-url")).toBe("not-a-url")
  })

  it("handles cancelling and wrapping-up edge branches", () => {
    expect(inspectStatusLine({ isCancelling: true })).toBe(INSPECT_PROGRESS_COPY.stopped)
    expect(
      inspectStatusLine({
        progress: 92,
        completedPages: 3,
        totalPages: 3,
        pageCountKnown: true,
        inProgressPages: 0,
      })
    ).toBe(INSPECT_PROGRESS_COPY.wrappingUp)
    expect(
      inspectStatusLine({
        progress: 5,
        stage: "discovering pages",
        elapsedMs: 15_000,
        completedPages: 0,
        totalPages: 2,
      })
    ).toBe(INSPECT_PROGRESS_COPY.connecting)
  })
})

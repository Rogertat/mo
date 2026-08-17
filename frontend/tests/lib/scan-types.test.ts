import { describe, expect, test as it } from "@jest/globals"
import {
  SCAN_TYPE_DEEP,
  SCAN_TYPE_OPTIONS,
  SCAN_TYPE_PAGE,
  SCAN_TYPE_TAG,
  auditDepthForScanType,
  scanTypeAutoSelectsInteractions,
  scanTypeLabel,
  scanTypeRequiresInteractionStep,
} from "@/lib/scan-types"

describe("scan-types", () => {
  it("identifies which scan types need the interactions step", () => {
    expect(scanTypeRequiresInteractionStep(SCAN_TYPE_TAG)).toBe(false)
    expect(scanTypeRequiresInteractionStep(SCAN_TYPE_DEEP)).toBe(false)
    expect(scanTypeRequiresInteractionStep(SCAN_TYPE_PAGE)).toBe(true)
  })

  it("auto-selects interactions only for Deep Scan", () => {
    expect(scanTypeAutoSelectsInteractions(SCAN_TYPE_DEEP)).toBe(true)
    expect(scanTypeAutoSelectsInteractions(SCAN_TYPE_TAG)).toBe(false)
    expect(scanTypeAutoSelectsInteractions(SCAN_TYPE_PAGE)).toBe(false)
  })

  it("maps scan types to legacy audit_depth values", () => {
    expect(auditDepthForScanType(SCAN_TYPE_TAG)).toBe("single")
    expect(auditDepthForScanType(SCAN_TYPE_PAGE)).toBe("single")
    expect(auditDepthForScanType(SCAN_TYPE_PAGE, "manual_entry")).toBe("manual_entry")
    expect(auditDepthForScanType(SCAN_TYPE_DEEP)).toBe("all")
  })

  it("returns human labels", () => {
    expect(scanTypeLabel(SCAN_TYPE_TAG)).toBe("Tag Scan")
    expect(scanTypeLabel(SCAN_TYPE_PAGE)).toBe("Page Scan")
    expect(scanTypeLabel(SCAN_TYPE_DEEP)).toBe("Deep Scan")
  })

  it("shows Diagnose card copy for Tag, Page, and Deep Scan", () => {
    const byValue = Object.fromEntries(SCAN_TYPE_OPTIONS.map((opt) => [opt.value, opt]))
    expect(byValue[SCAN_TYPE_TAG]).toMatchObject({
      duration: "~1–5 mins",
      description:
        "Use this to check whether the live container is set up correctly — tags, rules, and metadata.",
      learnHint: "You'll learn: if the setup looks right.",
      nextHint: "Next: you can start from here. No interaction pick.",
    })
    expect(byValue[SCAN_TYPE_PAGE]).toMatchObject({
      duration: "~2–8 mins",
      learnHint: "You'll learn: what's missing, wrong, or unused on 1–5 pages.",
      nextHint: "Next: choose those pages below, then which interactions to check.",
    })
    expect(byValue[SCAN_TYPE_DEEP]).toMatchObject({
      duration: "~30–60+ mins",
      learnHint: "You'll learn: site-wide gaps, not just one URL.",
      nextHint: "Allow extra time. Interactions are included by default.",
    })
  })
})

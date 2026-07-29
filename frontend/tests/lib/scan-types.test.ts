import { describe, expect, it } from "vitest"
import {
  SCAN_TYPE_DEEP,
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
    expect(auditDepthForScanType(SCAN_TYPE_PAGE, "all")).toBe("all")
    expect(auditDepthForScanType(SCAN_TYPE_DEEP)).toBe("all")
  })

  it("returns human labels", () => {
    expect(scanTypeLabel(SCAN_TYPE_TAG)).toBe("Tag Scan")
    expect(scanTypeLabel(SCAN_TYPE_PAGE)).toBe("Page Scan")
    expect(scanTypeLabel(SCAN_TYPE_DEEP)).toBe("Deep Scan")
  })
})

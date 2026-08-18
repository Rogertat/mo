import { describe, expect, it } from "@jest/globals"
import { resolveInspectPlannedPages } from "@/lib/inspect-planned-pages"

describe("resolveInspectPlannedPages", () => {
  it("resolves single-page GTM from audit metadata immediately", () => {
    const planned = resolveInspectPlannedPages({
      depth: "10",
      audit: {
        evidence_summary: { total_urls: 1, completed_urls: 0 },
        technical_details: {
          scan_type: "deep_scan",
          audit_depth_requested: "single",
          requested_urls: ["https://example.com/"],
        },
      },
    })

    expect(planned.plannedTotalResolved).toBe(true)
    expect(planned.totalUrls).toBe(1)
  })

  it("uses requested_urls length for page_scan", () => {
    const planned = resolveInspectPlannedPages({
      audit: {
        technical_details: {
          scan_type: "page_scan",
          requested_urls: [
            "https://example.com/a",
            "https://example.com/b",
            "https://example.com/c",
          ],
        },
      },
    })

    expect(planned).toEqual({
      totalUrls: 3,
      plannedTotalResolved: true,
      depthKey: "single",
    })
  })

  it("uses fixed depth caps without waiting for discovery", () => {
    expect(resolveInspectPlannedPages({ depth: "25" })).toMatchObject({
      totalUrls: 25,
      plannedTotalResolved: true,
    })
  })

  it("keeps entire-site scans unresolved until discovery reports a total", () => {
    const planned = resolveInspectPlannedPages({
      depth: "all",
      audit: {
        technical_details: {
          scan_type: "deep_scan",
          audit_depth_requested: "all",
          requested_urls: ["https://example.com/"],
        },
      },
    })

    expect(planned.plannedTotalResolved).toBe(false)
  })
})

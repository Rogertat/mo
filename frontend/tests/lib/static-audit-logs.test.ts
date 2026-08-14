import {
  buildCustomerFacingAuditLogs,
  resolveAuditLogPlatformLabel,
  visibleCustomerLogCount,
} from "@/lib/static-audit-logs"

describe("static-audit-logs", () => {
  it("builds customer-facing logs with platform, pages, and interactions", () => {
    const lines = buildCustomerFacingAuditLogs({
      platformLabel: "Adobe Launch",
      totalPages: 1,
      interactionLabels: ["Page Load", "Button click", "Scroll"],
    })
    expect(lines[0]).toContain("Starting diagnosis for Adobe Launch")
    expect(lines.some((l) => l.includes("Audit scope: 1 page"))).toBe(true)
    expect(lines.some((l) => l.includes("Interactions selected: Page Load, Button click, Scroll"))).toBe(
      true
    )
    expect(lines.some((l) => l.includes("Page 1 of 1 completed"))).toBe(true)
    expect(lines[lines.length - 1]).toContain("Diagnosis completed successfully")
    expect(lines.some((l) => /^\s*INFO\b/.test(l))).toBe(false)
    // Must not leak probe/engine internals
    expect(lines.join("\n")).not.toMatch(/AppMeasurement|dataLayer|RSID|probe|selector/i)
  })

  it("resolves platform labels", () => {
    expect(resolveAuditLogPlatformLabel("adobe_launch")).toBe("Adobe Launch")
    expect(resolveAuditLogPlatformLabel("gtm")).toContain("GTM")
    expect(resolveAuditLogPlatformLabel("aep_websdk")).toContain("Experience Platform")
  })

  it("reveals more lines as progress and pages complete", () => {
    const total = 20
    const early = visibleCustomerLogCount({
      totalLines: total,
      progress: 5,
      completedPages: 0,
      totalPages: 1,
    })
    const mid = visibleCustomerLogCount({
      totalLines: total,
      progress: 50,
      completedPages: 0,
      totalPages: 1,
    })
    const done = visibleCustomerLogCount({
      totalLines: total,
      progress: 100,
      completedPages: 1,
      totalPages: 1,
      isComplete: true,
    })
    expect(early).toBeGreaterThanOrEqual(7)
    expect(mid).toBeGreaterThan(early)
    expect(done).toBe(total)
  })
})

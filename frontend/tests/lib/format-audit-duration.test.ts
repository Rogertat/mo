import {
  formatAuditElapsedLabel,
  parseScanningTimeToSeconds,
  resolveAuditElapsedSeconds,
} from "@/lib/format-audit-duration"

describe("formatAuditElapsedLabel", () => {
  it("formats seconds compactly", () => {
    expect(formatAuditElapsedLabel(30)).toBe("30s")
    expect(formatAuditElapsedLabel(0)).toBe("0s")
  })

  it("formats minutes with remaining seconds", () => {
    expect(formatAuditElapsedLabel(140)).toBe("2 mins 20 seconds")
    expect(formatAuditElapsedLabel(60)).toBe("1 min")
  })

  it("formats hours with minutes and seconds", () => {
    expect(formatAuditElapsedLabel(7355)).toBe("2 hr 2 minutes 35 seconds")
    expect(formatAuditElapsedLabel(3600)).toBe("1 hr")
  })
})

describe("parseScanningTimeToSeconds", () => {
  it("parses compact scanning_time strings", () => {
    expect(parseScanningTimeToSeconds("30s")).toBe(30)
    expect(parseScanningTimeToSeconds("2m 15s")).toBe(135)
    expect(parseScanningTimeToSeconds("1h 2m 5s")).toBe(3725)
  })
})

describe("resolveAuditElapsedSeconds", () => {
  it("prefers wall-clock total over short audit setup stage", () => {
    expect(
      resolveAuditElapsedSeconds({
        performance_metrics: {
          audit: { duration_seconds: 1 },
          diagnosis: { duration_seconds: 120 },
          total: { duration_seconds: 121 },
        },
      })
    ).toBe(121)
  })

  it("uses evidence duration_seconds when present", () => {
    expect(
      resolveAuditElapsedSeconds({
        evidence_summary: { duration_seconds: 95, scanning_time: "1s" },
        performance_metrics: {
          audit: { duration_seconds: 1 },
        },
      })
    ).toBe(95)
  })

  it("sums audit+diagnosis when total is missing", () => {
    expect(
      resolveAuditElapsedSeconds({
        performance_metrics: {
          audit: { duration_seconds: 2 },
          diagnosis: { duration_seconds: 88 },
        },
      })
    ).toBe(90)
  })

  it("falls back to scanning_time", () => {
    expect(
      resolveAuditElapsedSeconds({
        evidence_summary: { scanning_time: "2m 15s" },
      })
    ).toBe(135)
  })
})

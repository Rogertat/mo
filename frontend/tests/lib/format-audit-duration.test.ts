import {
  formatAuditElapsedLabel,
  parseScanningTimeToSeconds,
  resolveAuditElapsedSeconds,
} from "@/lib/format-audit-duration"

describe("formatAuditElapsedLabel", () => {
  it("formats seconds compactly", () => {
    expect(formatAuditElapsedLabel(30)).toBe("30 sec")
    expect(formatAuditElapsedLabel(15)).toBe("15 sec")
    expect(formatAuditElapsedLabel(0)).toBe("0 sec")
  })

  it("formats minutes with remaining seconds", () => {
    expect(formatAuditElapsedLabel(72)).toBe("1 min 12 sec")
    expect(formatAuditElapsedLabel(140)).toBe("2 min 20 sec")
    expect(formatAuditElapsedLabel(60)).toBe("1 min")
  })

  it("formats hours with minutes and seconds", () => {
    expect(formatAuditElapsedLabel(7355)).toBe("2 hr 2 min 35 sec")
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

  it("prefers run_audit wall clock over inflated evidence duration", () => {
    expect(
      resolveAuditElapsedSeconds({
        created_date: "2026-08-18T14:24:00.000Z",
        evidence_summary: { duration_seconds: 296.111, scanning_time: "4m 56s" },
        technical_details: {
          run_audit_started_at: "2026-08-18T14:26:28.526647+00:00",
          run_audit_finished_at: "2026-08-18T14:28:56.111133+00:00",
          run_audit_moves: [
            { at: "2026-08-18T14:26:28.526647+00:00", move: "page_visit_start" },
          ],
        },
      })
    ).toBeCloseTo(148, 0)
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

  it("falls back to created_date vs last_progress_at", () => {
    expect(
      resolveAuditElapsedSeconds({
        created_date: "2026-08-13T08:49:05.000Z",
        last_progress_at: "2026-08-13T08:50:17.000Z",
      })
    ).toBe(72)
  })

  it("falls back to celery finish timestamp for Adobe/GTM/AEP", () => {
    expect(
      resolveAuditElapsedSeconds({
        created_date: "2026-08-14T00:18:05.000Z",
        technical_details: {
          run_audit_finished_at: "2026-08-14T00:19:17.000Z",
        },
      })
    ).toBe(72)
  })
})

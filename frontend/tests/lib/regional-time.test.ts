import {
  dateTimeLocalToUtcIso,
  formatRegionalDateTime,
  normalizeRegionalTimezoneId,
  utcToDateTimeLocalInput,
} from "@/lib/regional-time"

describe("regional-time", () => {
  it("normalizes legacy white-label timezone labels", () => {
    expect(normalizeRegionalTimezoneId("UTC+05:30 Chennai")).toBe("IST")
    expect(normalizeRegionalTimezoneId("UTC")).toBe("UTC")
    expect(normalizeRegionalTimezoneId("IST")).toBe("IST")
  })

  it("formats UTC timestamps in IST", () => {
    const formatted = formatRegionalDateTime(
      "2026-08-12T08:30:00.000Z",
      undefined,
      "Asia/Kolkata",
    )
    expect(formatted).toContain("2026")
    expect(formatted).toMatch(/14:00|2:00/)
  })

  it("round-trips datetime-local through UTC for IST", () => {
    const local = utcToDateTimeLocalInput("2026-08-12T08:30:00.000Z", "Asia/Kolkata")
    expect(local).toBe("2026-08-12T14:00")
    const utc = dateTimeLocalToUtcIso(local, "Asia/Kolkata")
    expect(utc).toBe("2026-08-12T08:30:00.000Z")
  })
})

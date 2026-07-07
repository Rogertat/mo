import { auditUrlsEquivalent, ensureScanUrl, matchScenarioUrlToRequestedBucket, normalizeAuditUrl } from "@/lib/audit-url-normalize"

describe("matchScenarioUrlToRequestedBucket", () => {
  it("maps www vs apex to the same requested bucket", () => {
    const requested = ["https://luma.enablementadobe.com/"]
    const bucket = matchScenarioUrlToRequestedBucket(
      "https://www.luma.enablementadobe.com/",
      requested
    )
    expect(bucket).toBe("https://luma.enablementadobe.com/")
  })

  it("maps audit root URL to requested bucket when paths match host", () => {
    const requested = ["https://luma.enablementadobe.com/"]
    const bucket = matchScenarioUrlToRequestedBucket(
      "https://luma.enablementadobe.com/en",
      requested
    )
    expect(bucket).toBe("https://luma.enablementadobe.com/")
  })
})

describe("normalizeAuditUrl", () => {
  it("strips www and forces https", () => {
    expect(normalizeAuditUrl("http://www.bankofamerica.com/")).toBe(
      "https://bankofamerica.com/"
    )
  })

  it("treats apex and www hosts as equivalent", () => {
    expect(
      auditUrlsEquivalent(
        "https://www.bankofamerica.com/",
        "https://bankofamerica.com/"
      )
    ).toBe(true)
  })

  it("removes trailing slash on non-root paths", () => {
    expect(normalizeAuditUrl("https://example.com/foo/")).toBe(
      "https://example.com/foo"
    )
  })

  it("uses http for localhost dev targets", () => {
    expect(ensureScanUrl("localhost:8001")).toBe("http://localhost:8001")
    expect(normalizeAuditUrl("http://localhost:8001/")).toBe(
      "http://localhost:8001/"
    )
  })
})

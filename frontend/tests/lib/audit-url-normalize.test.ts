import { auditUrlsEquivalent, ensureScanUrl, matchScenarioUrlToRequestedBucket, normalizeAuditUrl, validateScanUrlInput } from "@/lib/audit-url-normalize"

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

describe("validateScanUrlInput", () => {
  it("rejects empty input", () => {
    expect(validateScanUrlInput("")).toEqual({
      ok: false,
      error: "Please enter a domain URL",
    })
    expect(validateScanUrlInput("   ")).toEqual({
      ok: false,
      error: "Please enter a domain URL",
    })
  })

  it("rejects spaces and single-label hosts", () => {
    expect(validateScanUrlInput("not a url").ok).toBe(false)
    expect(validateScanUrlInput("notaurl").ok).toBe(false)
  })

  it("accepts domains with or without scheme", () => {
    expect(validateScanUrlInput("example.com")).toEqual({
      ok: true,
      url: "https://example.com",
    })
    expect(validateScanUrlInput("https://www.example.com/path")).toEqual({
      ok: true,
      url: "https://www.example.com/path",
    })
  })

  it("accepts localhost and IPv4", () => {
    expect(validateScanUrlInput("localhost:3000")).toEqual({
      ok: true,
      url: "http://localhost:3000",
    })
    expect(validateScanUrlInput("127.0.0.1:8080").ok).toBe(true)
  })
})

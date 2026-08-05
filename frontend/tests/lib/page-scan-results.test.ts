import {
  buildPageScanExportSummary,
  formatPageScanCompletenessLabel,
  isPageScanAuditData,
  readPageScanPageRows,
  readPageScanVerificationSummary,
} from "@/lib/page-scan-results"

const sampleAudit = {
  url: "https://example.com",
  evidence_summary: {
    scan_type: "page_scan",
    completeness_status: "partial",
    validation_status: "issues_found",
    exact_validation_run: true,
    exact_validation_pass: false,
    coverage_summary: {
      scan_type: "page_scan",
      urls_declared: 2,
      urls_checked: 1,
      urls_failed: 1,
      exact_validation_run: true,
      exact_validation_pass: false,
    },
  },
  technical_details: {
    scan_type: "page_scan",
    bfs_skipped: true,
    requested_urls: ["https://example.com/", "https://example.com/about"],
    successful_urls: ["https://example.com/"],
    failed_urls: ["https://example.com/about"],
    page_scan_outcomes: [
      { url: "https://example.com/", ok: true, scenario_count: 3, mode: "cdp_slice" },
      { url: "https://example.com/about", ok: false, scenario_count: 0, mode: "cdp_error" },
    ],
  },
}

describe("page-scan-results", () => {
  it("detects page scan audits", () => {
    expect(isPageScanAuditData(sampleAudit)).toBe(true)
    expect(isPageScanAuditData({ evidence_summary: { scan_type: "deep_scan" } })).toBe(false)
  })

  it("builds per-page coverage rows", () => {
    const rows = readPageScanPageRows(sampleAudit)
    expect(rows).toHaveLength(2)
    expect(rows[0]).toMatchObject({ url: "https://example.com/", status: "checked" })
    expect(rows[1]).toMatchObject({
      url: "https://example.com/about",
      status: "could_not_check",
    })
  })

  it("marks partial when a selected page failed", () => {
    const summary = readPageScanVerificationSummary(sampleAudit)
    expect(summary.completenessStatus).toBe("partial")
    expect(summary.isPartial).toBe(true)
    expect(summary.scopeLine).toMatch(/Selected pages only/i)
    expect(formatPageScanCompletenessLabel("partial")).toBe("Completed with gaps")
  })

  it("builds export summary with partial warning", () => {
    const exported = buildPageScanExportSummary(sampleAudit)
    expect(exported?.partialWarning).toMatch(/PARTIAL RESULTS/i)
    expect(exported?.urlsFailed).toBe(1)
    expect(exported?.pageRows).toHaveLength(2)
  })
})

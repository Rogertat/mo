import {
  buildDeepScanCoverageStatLines,
  buildDeepScanExportSummary,
  formatDeepScanCompletenessLabel,
  formatDeepScanValidationLabel,
  isDeepScanAuditData,
  normalizeDeepScanValidationStatus,
  readDeepScanCompletenessStatus,
  readDeepScanInventoryCache,
  readDeepScanVerificationSummary,
} from "@/lib/deep-scan-results"

const sampleAudit = {
  url: "https://example.com",
  evidence_summary: {
    scan_type: "deep_scan",
    completeness_status: "partial",
    validation_status: "issues_found",
    exact_validation_run: true,
    exact_validation_pass: false,
    coverage_summary: {
      scan_type: "deep_scan",
      urls_declared: 50,
      urls_checked: 48,
      urls_failed: 2,
      urls_skipped: 0,
      interactions_discovered: 120,
      interactions_terminal: 110,
      interactions_skipped: 8,
      interaction_failures: 2,
      journeys_total: 1,
      journeys_completed: 1,
      exact_validation_run: true,
      exact_validation_pass: false,
      skipped_items: [
        {
          type: "interaction",
          reason: "risky text or href token: buy now",
          message: "Not checked for safety",
        },
      ],
    },
  },
  technical_details: {
    scan_type: "deep_scan",
    inventory_reconciliation: {
      inventory_cache: {
        hit: true,
        seeded_urls: 12,
        invalidation_reason: "",
      },
    },
  },
}

describe("deep-scan-results", () => {
  it("detects deep scan audits", () => {
    expect(isDeepScanAuditData(sampleAudit)).toBe(true)
    expect(isDeepScanAuditData({ evidence_summary: { scan_type: "tag_scan" } })).toBe(false)
    expect(isDeepScanAuditData(null)).toBe(false)
  })

  it("formats completeness and validation labels", () => {
    expect(formatDeepScanCompletenessLabel("complete")).toBe("Scan complete")
    expect(formatDeepScanCompletenessLabel("partial")).toBe("Completed with gaps")
    expect(formatDeepScanValidationLabel("no_issues")).toBe("No issues")
    expect(formatDeepScanValidationLabel("issues_found")).toBe("Issues found")
  })

  it("normalizes legacy validation statuses and pending fallback", () => {
    expect(normalizeDeepScanValidationStatus("passed")).toBe("no_issues")
    expect(normalizeDeepScanValidationStatus("pending", sampleAudit)).toBe("issues_found")
    expect(normalizeDeepScanValidationStatus("pending", {
      evidence_summary: { scan_type: "deep_scan", coverage_summary: {} },
    })).toBe("not_run")
  })

  it("builds verification summary with cache and skip reasons", () => {
    const summary = readDeepScanVerificationSummary(sampleAudit)
    expect(summary.completenessStatus).toBe("partial")
    expect(summary.isPartial).toBe(true)
    expect(summary.validationStatus).toBe("issues_found")
    expect(summary.statLines.some((line) => /Pages —/.test(line))).toBe(true)
    expect(summary.skippedItems).toHaveLength(1)
    expect(summary.inventoryCacheLine).toMatch(/cache reused/i)
  })

  it("builds export summary with partial warning", () => {
    const exportSummary = buildDeepScanExportSummary(sampleAudit)
    expect(exportSummary).not.toBeNull()
    expect(exportSummary?.partialWarning).toMatch(/PARTIAL RESULTS/i)
    expect(exportSummary?.urlsDeclared).toBe(50)
    expect(exportSummary?.inventoryCacheHit).toBe(true)
  })

  it("reads inventory cache and completeness independently", () => {
    expect(readDeepScanCompletenessStatus(sampleAudit)).toBe("partial")
    expect(readDeepScanInventoryCache(sampleAudit)?.seededUrls).toBe(12)
    expect(buildDeepScanCoverageStatLines(sampleAudit).length).toBeGreaterThan(0)
  })

  it("surfaces inventory truncation without implying whole-site coverage", () => {
    const truncatedAudit = {
      ...sampleAudit,
      evidence_summary: {
        ...sampleAudit.evidence_summary,
        completeness_status: "complete",
        inventory_truncated: true,
        coverage_summary: {
          ...sampleAudit.evidence_summary.coverage_summary,
          completeness_status: "complete",
          inventory_truncated: true,
          discovery_max_pages: 200,
        },
      },
    }
    const summary = readDeepScanVerificationSummary(truncatedAudit)
    expect(summary.isPartial).toBe(true)
    expect(summary.disclaimer).toMatch(/not the whole site/i)
    expect(summary.statLines.some((line) => /truncated/i.test(line))).toBe(true)
    const exported = buildDeepScanExportSummary(truncatedAudit)
    expect(exported?.partialWarning).toMatch(/whole-site|capped/i)
  })
})

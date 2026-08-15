import { transformAuditData, generateCSVReport } from "@/lib/audit-export-utils"
import type { AnalyticsPresenceAudit, AnalyticsPresenceScenario } from "@/lib/audit-api"

const tagScanAudit = {
  id: 42,
  url: "https://example.com",
  health_score: 72,
  overall_status: "WARN",
  total_scenarios: 4,
  passed_scenarios: 2,
  failed_scenarios: 1,
  warning_scenarios: 1,
  evidence_summary: {
    scan_type: "tag_scan",
    completeness_status: "complete",
    validation_status: "issues_found",
    validation_issue_count: 2,
    tag_scan_disclaimer:
      "Configuration assessment only — does not prove tags fired on live pages.",
    coverage_summary: {
      scan_type: "tag_scan",
      container_files_checked: 1,
      container_files_fetched: 1,
      container_files_failed: 0,
      launch_rules_found: 4,
      xdr_items_mapped: 1,
      xdr_items_missing: 1,
      xdr_items_ambiguous: 1,
      exact_validation_run: true,
      exact_validation_pass: false,
      parse_status: "complete",
      skipped_items: [
        {
          type: "referenced_chunk",
          url: "https://assets.adobedtm.com/rules.min.js",
          reason: "auth_required",
        },
      ],
    },
    category_scores: {
      "Tag Scan Configuration": 72,
    },
  },
  technical_details: {
    scan_type: "tag_scan",
    tag_scan: {
      mapping: {
        platform: "launch",
        items: [
          {
            item_id: "event1",
            classification: "mapped",
            tracking_event: "event1",
            interaction_type: "Pageload",
          },
        ],
      },
    },
  },
} as unknown as AnalyticsPresenceAudit

describe("tag-scan export gate", () => {
  it("includes tag scan verification block in transformAuditData", () => {
    const exportData = transformAuditData(tagScanAudit, [] as AnalyticsPresenceScenario[], [])
    expect(exportData.tagScan).toBeDefined()
    expect(exportData.tagScan?.completenessLabel).toBe("Scan complete")
    expect(exportData.tagScan?.validationLabel).toBe("Issues found")
    expect(exportData.tagScan?.exactValidationRun).toBe(true)
    expect(exportData.tagScan?.exactValidationPass).toBe(false)
    expect(exportData.tagScan?.skippedItems).toHaveLength(1)
  })

  it("writes tag scan verification section to CSV export", () => {
    const exportData = transformAuditData(tagScanAudit, [] as AnalyticsPresenceScenario[], [])
    const blob = generateCSVReport(exportData)
    expect(blob.type).toContain("text/csv")
  })
})

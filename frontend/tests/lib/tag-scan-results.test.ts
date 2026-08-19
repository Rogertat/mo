import {
  buildTagScanExportSummary,
  buildTagScanTableRows,
  buildTagScanUrlGroups,
  formatTagScanCompletenessLabel,
  formatTagScanDetail,
  formatTagScanInteractionType,
  formatTagScanMetadata,
  formatTagScanTechnicalFix,
  formatTagScanValidationLabel,
  isTagScanAuditData,
  normalizeTagScanValidationStatus,
  readTagScanDraftBlueprint,
  readTagScanDraftMetricCount,
  readTagScanMappingItems,
  readTagScanSkippedItems,
  readTagScanVerificationSummary,
  tagScanClassificationToIssueLabel,
  tagScanClassificationToScenarioStatus,
  TAG_SCAN_METADATA_LABEL,
  TAG_SCAN_NOT_IN_SCOPE_LABEL,
  TAG_SCAN_TECHNICAL_FIX_LABEL,
} from "../../lib/tag-scan-results"

const sampleAudit = {
  url: "https://example.com",
  evidence_summary: {
    scan_type: "tag_scan",
    completeness_status: "complete",
    validation_status: "issues_found",
    validation_issue_count: 2,
    exact_validation_run: true,
    exact_validation_pass: false,
    tag_scan_disclaimer:
      "Configuration assessment only — does not prove tags fired on live pages.",
    coverage_summary: {
      scan_type: "tag_scan",
      container_files_checked: 1,
      platforms_detected: ["adobe_launch"],
      launch_rules_found: 4,
      xdr_items_mapped: 1,
      xdr_items_missing: 1,
      xdr_items_ambiguous: 1,
      exact_validation_run: true,
      exact_validation_pass: false,
      container_files_fetched: 1,
      container_files_failed: 0,
      parse_status: "complete",
      skipped_items: [
        {
          type: "referenced_chunk",
          url: "https://assets.adobedtm.com/rules.min.js",
          reason: "auth_required",
          message: "HTTP 403",
        },
      ],
    },
  },
  technical_details: {
    scan_type: "tag_scan",
    tag_scan: {
      mapping: {
        platform: "launch",
        counts: {
          mapped: 1,
          missing: 1,
          ambiguous: 1,
          unsupported: 0,
          not_applicable: 1,
        },
        items: [
          {
            item_id: "event1",
            interaction_type: "Pageload",
            tracking_event: "event1",
            classification: "mapped",
            reason_code: "rule_action_chain_match",
            matched_rule_id: "RL-page-view",
            matched_rule_name: "All Pages - Page View",
            expected: { event_trigger_type: "Pageload" },
            observed: { matched_rule_name: "All Pages - Page View" },
          },
          {
            item_id: "lead_submit",
            interaction_type: "Click",
            tracking_event: "lead_submit",
            classification: "missing",
            reason_code: "no_matching_launch_rule",
          },
          {
            item_id: "signup_click",
            interaction_type: "Click",
            tracking_event: "signup_click",
            classification: "ambiguous",
            reason_code: "partial_rule_match",
            matched_rule_name: "Signup CTA Rule",
          },
          {
            item_id: "newsletter_signup",
            interaction_type: "Click",
            tracking_event: "newsletter_signup",
            classification: "not_applicable",
            reason_code: "platform_not_supported_in_launch_mapper",
          },
        ],
      },
    },
  },
}

describe("tag-scan-results", () => {
  it("detects tag scan audits from evidence_summary.scan_type", () => {
    expect(isTagScanAuditData(sampleAudit)).toBe(true)
    expect(isTagScanAuditData({ evidence_summary: { scan_type: "page_scan" } })).toBe(false)
    expect(isTagScanAuditData(null)).toBe(false)
  })

  it("reads verification summary and normalizes legacy validation statuses", () => {
    const verification = readTagScanVerificationSummary(sampleAudit)
    expect(verification.completenessStatus).toBe("complete")
    expect(verification.completenessLabel).toBe(formatTagScanCompletenessLabel("complete"))
    expect(verification.validationStatus).toBe("issues_found")
    expect(verification.validationLabel).toBe(formatTagScanValidationLabel("issues_found"))
    expect(verification.exactValidationRun).toBe(true)
    expect(verification.exactValidationPass).toBe(false)
    expect(verification.validationIssueCount).toBe(2)
    expect(verification.statLines.join(" ")).toContain("Launch rules found")
    expect(verification.statLines.join(" ")).toContain("mapped: 1")

    expect(normalizeTagScanValidationStatus("valid")).toBe("no_issues")
    expect(normalizeTagScanValidationStatus("invalid")).toBe("issues_found")
    expect(normalizeTagScanValidationStatus("pending", sampleAudit)).toBe("issues_found")
    expect(readTagScanSkippedItems(sampleAudit)).toHaveLength(1)
  })

  it("builds export summary for tag scan downloads", () => {
    const exportSummary = buildTagScanExportSummary(sampleAudit)
    expect(exportSummary).not.toBeNull()
    expect(exportSummary?.validationStatus).toBe("issues_found")
    expect(exportSummary?.containerFilesChecked).toBe(1)
    expect(exportSummary?.skippedItems).toHaveLength(1)
  })

  it("maps backend classifications to existing Johari issue labels", () => {
    expect(tagScanClassificationToScenarioStatus("mapped")).toBe("PASS")
    expect(tagScanClassificationToScenarioStatus("missing")).toBe("FAIL")
    expect(tagScanClassificationToScenarioStatus("ambiguous")).toBe("WARN")
    expect(tagScanClassificationToScenarioStatus("unsupported")).toBe("WARN")
    expect(tagScanClassificationToScenarioStatus("observed")).toBe("PASS")
    expect(tagScanClassificationToScenarioStatus("not_applicable")).toBe("INFO")

    expect(tagScanClassificationToIssueLabel("mapped")).toBe("Accurate")
    expect(tagScanClassificationToIssueLabel("missing")).toBe("Dark Data")
    expect(tagScanClassificationToIssueLabel("ambiguous")).toBe("Mistracked")
    expect(tagScanClassificationToIssueLabel("unsupported")).toBe("Mistracked")
    expect(tagScanClassificationToIssueLabel("observed")).toBe("Observed")
    expect(tagScanClassificationToIssueLabel("not_applicable")).toBe("Not Present")
  })

  it("formats detail with Current/Expected wording", () => {
    expect(formatTagScanDetail(sampleAudit.technical_details.tag_scan.mapping.items[0])).toMatch(
      /^Current:/
    )
    expect(formatTagScanDetail(sampleAudit.technical_details.tag_scan.mapping.items[1])).toMatch(
      /Expected:/
    )
    expect(formatTagScanDetail(sampleAudit.technical_details.tag_scan.mapping.items[2])).toMatch(
      /Current:.*Expected:/
    )
  })

  it("leaves technical fix as Not Applicable for all classifications", () => {
    expect(
      formatTagScanTechnicalFix(sampleAudit.technical_details.tag_scan.mapping.items[0])
    ).toBe(TAG_SCAN_TECHNICAL_FIX_LABEL)
    expect(
      formatTagScanTechnicalFix(sampleAudit.technical_details.tag_scan.mapping.items[3])
    ).toBe(TAG_SCAN_TECHNICAL_FIX_LABEL)
    expect(
      formatTagScanTechnicalFix(sampleAudit.technical_details.tag_scan.mapping.items[1])
    ).toBe(TAG_SCAN_TECHNICAL_FIX_LABEL)
  })

  it("builds url groups and table rows from persisted tag scan payload", () => {
    const items = readTagScanMappingItems(sampleAudit)
    expect(items).toHaveLength(4)

    const urlGroups = buildTagScanUrlGroups(sampleAudit)
    expect(urlGroups).toHaveLength(1)
    expect(urlGroups[0].url).toBe("https://example.com")
    expect(urlGroups[0].categories).toHaveLength(1)
    expect(urlGroups[0].allCategories[0].iterations).toHaveLength(4)

    const rows = buildTagScanTableRows(urlGroups[0], "all")
    expect(rows).toHaveLength(4)
    expect(rows.map((row) => row.issueTypeLabel)).toEqual([
      "Accurate",
      "Dark Data",
      "Mistracked",
      "Not Present",
    ])
    expect(rows[0].interaction).toBe("event1")
    expect(rows[0].interactionType).toBe("Page Load")
    expect(rows.every((row) => row.heal_supported === false)).toBe(true)
    expect(rows.every((row) => row.metadata === TAG_SCAN_METADATA_LABEL)).toBe(true)
    expect(rows.every((row) => row.recommendation === TAG_SCAN_TECHNICAL_FIX_LABEL)).toBe(true)
  })

  it("exports stable not-in-scope and not-applicable labels", () => {
    expect(TAG_SCAN_NOT_IN_SCOPE_LABEL).toBe("Not in scope")
    expect(TAG_SCAN_METADATA_LABEL).toBe("Not Applicable")
    expect(TAG_SCAN_TECHNICAL_FIX_LABEL).toBe("Not Applicable")
  })

  it("always returns Not Applicable for metadata regardless of platform or classification", () => {
    expect(formatTagScanMetadata()).toBe("Not Applicable")
    expect(
      formatTagScanMetadata({
        classification: "mapped",
        matched_rule_name: "All Pages - Page View",
        tracking_event: "page_view",
      })
    ).toBe("Not Applicable")
    expect(
      formatTagScanMetadata({
        classification: "missing",
        reason_code: "no_xdr_expectations",
        matched_rule_name: "GTM Tag",
        platform: "gtm",
      })
    ).toBe("Not Applicable")
  })

  it("formats launch event leaves for observed AEP inventory rows", () => {
    expect(formatTagScanInteractionType("click")).toBe("Click")
    expect(formatTagScanInteractionType("libraryLoaded")).toBe("Page Load")
    expect(formatTagScanInteractionType("unknown")).toBe("Unclassified")
  })

  it("keeps all-observed inventory rows visible in url groups", () => {
    const audit = {
      url: "https://xerabankaep.xerago.com/",
      evidence_summary: { scan_type: "tag_scan" },
      technical_details: {
        scan_type: "tag_scan",
        tag_scan: {
          mapping: {
            platform: "aep",
            counts: { observed: 2 },
            items: [
              {
                item_id: "rl1",
                interaction_type: "click",
                tracking_event: "Open an Account",
                classification: "observed",
                reason_code: "no_xdr_expectations",
              },
              {
                item_id: "rl2",
                interaction_type: "libraryLoaded",
                tracking_event: "Page View Rule Using API",
                classification: "observed",
                reason_code: "no_xdr_expectations",
              },
            ],
          },
        },
      },
    }
    const urlGroups = buildTagScanUrlGroups(audit)
    expect(urlGroups[0].categories).toHaveLength(1)
    expect(urlGroups[0].allCategories[0].iterations).toHaveLength(2)
    const rows = buildTagScanTableRows(urlGroups[0], "all")
    expect(rows).toHaveLength(2)
    expect(rows.map((row) => row.issueTypeLabel)).toEqual(["Observed", "Observed"])
    expect(rows.every((row) => !String(row.details ?? "").trim())).toBe(true)
  })

  it("explains observed-only rows when no XDR blueprint exists", () => {
    const item = {
      classification: "observed",
      reason_code: "no_xdr_expectations",
      tracking_event: "Page View Rule Using API",
      matched_rule_name: "Page View Rule Using API",
    }
    expect(formatTagScanDetail(item)).toContain("observed inventory only")
    expect(formatTagScanDetail(item)).toContain("not a mapping error")
  })

  it("reads draft blueprint helpers from tag scan payload", () => {
    const audit = {
      ...sampleAudit,
      technical_details: {
        ...sampleAudit.technical_details,
        tag_scan: {
          ...sampleAudit.technical_details.tag_scan,
          draft_blueprint: {
            project_title: "Demo",
            goals: [{ goal_id: -1, goal_name: "Draft from Tag Scan" }],
            draft_meta: { metric_count: 2 },
          },
        },
      },
      evidence_summary: {
        ...sampleAudit.evidence_summary,
        coverage_summary: {
          ...sampleAudit.evidence_summary.coverage_summary,
          draft_metric_count: 2,
        },
      },
    }
    expect(readTagScanDraftBlueprint(audit)?.draft_meta?.metric_count).toBe(2)
    expect(readTagScanDraftMetricCount(audit)).toBe(2)
  })

  it("always returns Not Applicable for technical fix regardless of platform", () => {
    expect(formatTagScanTechnicalFix()).toBe("Not Applicable")
    expect(
      formatTagScanTechnicalFix({
        classification: "missing",
        tracking_event: "page_view",
      })
    ).toBe("Not Applicable")
    expect(
      formatTagScanTechnicalFix(
        {
          classification: "missing",
          reason_code: "no_xdr_expectations",
        },
        "aep"
      )
    ).toBe("Not Applicable")
  })
})

describe("tag-scan-results legacy audit safety", () => {
  const legacyAudit = {
    url: "https://example.com",
    evidence_summary: {},
    technical_details: { audit_type: "adobe_analytics" },
  }

  it("does not treat legacy audits as tag scan", () => {
    expect(isTagScanAuditData(legacyAudit)).toBe(false)
    expect(readTagScanMappingItems(legacyAudit)).toEqual([])
    expect(buildTagScanUrlGroups(legacyAudit)).toEqual([
      {
        url: "https://example.com",
        categories: [],
        allCategories: [],
      },
    ])
  })
})

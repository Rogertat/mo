import React from "react"
import { render, screen } from "@testing-library/react"
import "@testing-library/jest-dom"

import { TagScanSummary } from "@/components/tag-scan-summary"

const sampleAudit = {
  url: "https://example.com",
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
      platforms_detected_display: ["Adobe Launch"],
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
  },
  technical_details: {
    scan_type: "tag_scan",
    tag_scan: {
      mapping: {
        platform: "launch",
        items: [],
      },
    },
  },
}

describe("TagScanSummary exit gate UI", () => {
  it("shows configuration disclaimer and completeness/validation badges", () => {
    render(<TagScanSummary audit={sampleAudit} />)

    expect(screen.getByText(/Tag Scan — configuration assessment/i)).toBeInTheDocument()
    expect(
      screen.getByText(/does not prove tags fired on live pages/i)
    ).toBeInTheDocument()
    expect(screen.getByText(/Completeness: Scan complete/i)).toBeInTheDocument()
    expect(screen.getByText(/Validation: Issues found/i)).toBeInTheDocument()
    expect(screen.getByText(/Container validation issues/i)).toBeInTheDocument()
    expect(screen.getByText(/Validation flagged 2 configuration issues/i)).toBeInTheDocument()
  })

  it("never surfaces pending validation label on completed scans", () => {
    const pendingAudit = {
      ...sampleAudit,
      evidence_summary: {
        ...sampleAudit.evidence_summary,
        validation_status: "pending",
      },
    }
    render(<TagScanSummary audit={pendingAudit} />)
    expect(screen.queryByText(/Validation: Validation pending/i)).not.toBeInTheDocument()
    expect(screen.getByText(/Validation: Issues found/i)).toBeInTheDocument()
  })
})

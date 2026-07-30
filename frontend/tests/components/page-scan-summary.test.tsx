import React from "react"
import { render, screen } from "@testing-library/react"
import "@testing-library/jest-dom"

import { PageScanSummary } from "@/components/page-scan-summary"

const sampleAudit = {
  url: "https://example.com",
  evidence_summary: {
    scan_type: "page_scan",
    completeness_status: "complete",
    validation_status: "no_issues",
    exact_validation_run: true,
    exact_validation_pass: true,
    coverage_summary: {
      scan_type: "page_scan",
      urls_declared: 1,
      urls_checked: 1,
      urls_failed: 0,
      exact_validation_run: true,
      exact_validation_pass: true,
    },
  },
  technical_details: {
    scan_type: "page_scan",
    requested_urls: ["https://example.com/"],
    successful_urls: ["https://example.com/"],
    page_scan_outcomes: [
      { url: "https://example.com/", ok: true, scenario_count: 2, mode: "stub_no_browser" },
    ],
  },
}

describe("PageScanSummary", () => {
  it("shows selected-pages scope and badges", () => {
    render(<PageScanSummary audit={sampleAudit} />)
    expect(screen.getByText(/Page Scan — selected pages only/i)).toBeInTheDocument()
    expect(screen.getByText(/Selected pages only — found:/i)).toBeInTheDocument()
    expect(screen.getByText(/Completeness: Scan complete/i)).toBeInTheDocument()
    expect(screen.getByText(/Per-page coverage/i)).toBeInTheDocument()
    expect(screen.getByText(/https:\/\/example\.com\//i)).toBeInTheDocument()
  })

  it("shows partial warning when coverage is incomplete", () => {
    const partial = {
      ...sampleAudit,
      evidence_summary: {
        ...sampleAudit.evidence_summary,
        completeness_status: "partial",
        validation_status: "not_run",
        exact_validation_run: false,
        exact_validation_pass: null,
        coverage_summary: {
          ...sampleAudit.evidence_summary.coverage_summary,
          urls_failed: 1,
          exact_validation_run: false,
        },
      },
      technical_details: {
        ...sampleAudit.technical_details,
        requested_urls: ["https://example.com/", "https://example.com/about"],
        failed_urls: ["https://example.com/about"],
      },
    }
    const onDownloadPartial = jest.fn()
    render(<PageScanSummary audit={partial} onDownloadPartial={onDownloadPartial} />)
    expect(
      screen.getByText(/Partial results — full selected-page coverage is not claimed/i)
    ).toBeInTheDocument()
    screen.getByRole("button", { name: /Download partial results/i }).click()
    expect(onDownloadPartial).toHaveBeenCalledTimes(1)
  })
})

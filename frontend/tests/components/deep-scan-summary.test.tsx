import React from "react"
import { render, screen } from "@testing-library/react"
import "@testing-library/jest-dom"

import { DeepScanSummary } from "@/components/deep-scan-summary"

const sampleAudit = {
  url: "https://example.com",
  evidence_summary: {
    scan_type: "deep_scan",
    completeness_status: "complete",
    validation_status: "no_issues",
    exact_validation_run: true,
    exact_validation_pass: true,
    coverage_summary: {
      scan_type: "deep_scan",
      urls_declared: 10,
      urls_checked: 10,
      urls_failed: 0,
      interactions_discovered: 20,
      interactions_terminal: 20,
      journeys_total: 0,
      journeys_completed: 0,
      exact_validation_run: true,
      exact_validation_pass: true,
    },
  },
  technical_details: {
    scan_type: "deep_scan",
  },
}

describe("DeepScanSummary exit gate UI", () => {
  it("shows runtime disclaimer and completeness/validation badges", () => {
    render(<DeepScanSummary audit={sampleAudit} />)

    expect(screen.getByText(/Deep Scan — runtime site assessment/i)).toBeInTheDocument()
    expect(screen.getByText(/Runtime browser assessment/i)).toBeInTheDocument()
    expect(screen.getByText(/Completeness: Scan complete/i)).toBeInTheDocument()
    expect(screen.getByText(/Validation: No issues/i)).toBeInTheDocument()
    expect(screen.getByText(/Runtime validation passed/i)).toBeInTheDocument()
  })

  it("shows partial warning banner for incomplete coverage", () => {
    const partialAudit = {
      ...sampleAudit,
      evidence_summary: {
        ...sampleAudit.evidence_summary,
        completeness_status: "partial",
        validation_status: "not_run",
        exact_validation_run: false,
        exact_validation_pass: null,
        coverage_summary: {
          ...sampleAudit.evidence_summary.coverage_summary,
          exact_validation_run: false,
          exact_validation_pass: null,
          urls_failed: 1,
        },
      },
    }
    const onDownloadPartial = jest.fn()
    const onRetryFailed = jest.fn()
    render(
      <DeepScanSummary
        audit={partialAudit}
        onDownloadPartial={onDownloadPartial}
        onRetryFailed={onRetryFailed}
      />
    )
    expect(screen.getByText(/Partial results — full coverage is not claimed/i)).toBeInTheDocument()
    screen.getByRole("button", { name: /Download partial results/i }).click()
    expect(onDownloadPartial).toHaveBeenCalledTimes(1)
    screen.getByRole("button", { name: /Retry failed pages/i }).click()
    expect(onRetryFailed).toHaveBeenCalledTimes(1)
  })
})

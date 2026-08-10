import { asString } from "@/lib/as-string"
/** Page Scan results helpers — selected-pages coverage (Phase 8 / G-082–G-084). */

export type PageScanAuditLike = {
  url?: string | null
  id?: number | null
  evidence_summary?: Record<string, unknown> | null
  technical_details?: Record<string, unknown> | null
}

export type PageScanCompletenessStatus =
  | "complete"
  | "partial"
  | "failed"
  | "pending"

export type PageScanValidationStatus =
  | "no_issues"
  | "issues_found"
  | "not_run"
  | "failed"
  | "pending"

export type PageScanBadgeVariant =
  | "completed"
  | "pending"
  | "failed"
  | "default"
  | "secondary"

export type PageScanPageRow = {
  url: string
  status: "checked" | "could_not_check" | "pending"
  scenarioCount?: number | null
  mode?: string | null
}

export type PageScanCoverageSummary = Record<string, unknown> & {
  scan_type?: string
  completeness_status?: string
  validation_status?: string
  urls_declared?: number
  urls_checked?: number
  urls_failed?: number
  urls_skipped?: number
  journeys_total?: number
  journeys_completed?: number
  exact_validation_run?: boolean
  exact_validation_pass?: boolean | null
}

export type PageScanVerificationSummary = {
  completenessStatus: PageScanCompletenessStatus
  completenessLabel: string
  validationStatus: PageScanValidationStatus
  validationLabel: string
  exactValidationRun: boolean
  exactValidationPass: boolean | null
  disclaimer: string
  scopeLine: string
  coverage: PageScanCoverageSummary | null
  pageRows: PageScanPageRow[]
  journeyLine: string | null
  isPartial: boolean
}

export type PageScanExportSummary = {
  completenessStatus: PageScanCompletenessStatus
  completenessLabel: string
  validationStatus: PageScanValidationStatus
  validationLabel: string
  disclaimer: string
  urlsDeclared: number | null
  urlsChecked: number | null
  urlsFailed: number | null
  pageRows: PageScanPageRow[]
  partialWarning: string | null
}

function readCoverageNumber(
  coverage: PageScanCoverageSummary | null,
  key: string
): number | null {
  if (!coverage) return null
  const value = Number(coverage[key])
  return Number.isFinite(value) ? value : null
}

export function isPageScanAuditData(audit: PageScanAuditLike | null | undefined): boolean {
  if (!audit) return false
  const evidenceScanType = asString(audit.evidence_summary?.scan_type)
    .trim()
    .toLowerCase()
  const technicalScanType = asString(audit.technical_details?.scan_type)
    .trim()
    .toLowerCase()
  return evidenceScanType === "page_scan" || technicalScanType === "page_scan"
}

export function readPageScanCoverageSummary(
  audit: PageScanAuditLike | null | undefined
): PageScanCoverageSummary | null {
  const fromEvidence = audit?.evidence_summary?.coverage_summary
  if (fromEvidence && typeof fromEvidence === "object") {
    return fromEvidence as PageScanCoverageSummary
  }
  const fromTechnical = audit?.technical_details?.coverage_summary
  if (fromTechnical && typeof fromTechnical === "object") {
    return fromTechnical as PageScanCoverageSummary
  }
  return null
}

export function readPageScanCompletenessStatus(
  audit: PageScanAuditLike | null | undefined
): PageScanCompletenessStatus {
  const raw = asString(audit?.evidence_summary?.completeness_status)
    .trim()
    .toLowerCase()
  if (raw === "complete" || raw === "partial" || raw === "failed") return raw
  const coverage = readPageScanCoverageSummary(audit)
  const fromCoverage = asString(coverage?.completeness_status)
    .trim()
    .toLowerCase()
  if (fromCoverage === "complete" || fromCoverage === "partial" || fromCoverage === "failed") {
    return fromCoverage
  }
  return raw === "pending" || !raw ? "pending" : "partial"
}

export function normalizePageScanValidationStatus(
  value: unknown,
  audit?: PageScanAuditLike | null
): PageScanValidationStatus {
  const normalized = asString(value).toLowerCase()
  if (normalized === "valid" || normalized === "passed") return "no_issues"
  if (normalized === "invalid") return "issues_found"
  if (
    normalized === "no_issues" ||
    normalized === "issues_found" ||
    normalized === "not_run" ||
    normalized === "failed"
  ) {
    return normalized
  }
  const coverage = readPageScanCoverageSummary(audit)
  if (coverage?.exact_validation_run === true) {
    return coverage.exact_validation_pass === true ? "no_issues" : "issues_found"
  }
  return "not_run"
}

export function readPageScanValidationStatus(
  audit: PageScanAuditLike | null | undefined
): PageScanValidationStatus {
  return normalizePageScanValidationStatus(
    audit?.evidence_summary?.validation_status ??
      readPageScanCoverageSummary(audit)?.validation_status,
    audit
  )
}

export function formatPageScanCompletenessLabel(
  status: PageScanCompletenessStatus
): string {
  switch (status) {
    case "complete":
      return "Scan complete"
    case "partial":
      return "Completed with gaps"
    case "failed":
      return "Could not complete"
    default:
      return "In progress"
  }
}

export function formatPageScanValidationLabel(status: PageScanValidationStatus): string {
  switch (status) {
    case "no_issues":
      return "No issues"
    case "issues_found":
      return "Issues found"
    case "failed":
      return "Validation failed"
    default:
      return "Not run"
  }
}

export function pageScanCompletenessBadgeVariant(
  status: PageScanCompletenessStatus
): PageScanBadgeVariant {
  switch (status) {
    case "complete":
      return "completed"
    case "failed":
      return "failed"
    case "partial":
      return "pending"
    default:
      return "secondary"
  }
}

export function pageScanValidationBadgeVariant(
  status: PageScanValidationStatus
): PageScanBadgeVariant {
  switch (status) {
    case "no_issues":
      return "completed"
    case "issues_found":
      return "pending"
    case "failed":
      return "failed"
    default:
      return "secondary"
  }
}

export function readPageScanPageRows(
  audit: PageScanAuditLike | null | undefined
): PageScanPageRow[] {
  const technical = audit?.technical_details ?? {}
  const requested = Array.isArray(technical.requested_urls)
    ? (technical.requested_urls as unknown[]).map((u) => asString(u)).filter(Boolean)
    : []
  const successful = new Set(
    (Array.isArray(technical.successful_urls) ? technical.successful_urls : []).map((u) =>
      asString(u)
    )
  )
  const failed = new Set(
    (Array.isArray(technical.failed_urls) ? technical.failed_urls : []).map((u) => asString(u))
  )
  const outcomes = Array.isArray(technical.page_scan_outcomes)
    ? (technical.page_scan_outcomes as Array<Record<string, unknown>>)
    : []
  const outcomeByUrl = new Map(
    outcomes
      .filter((row) => row && typeof row === "object" && row.url)
      .map((row) => [asString(row.url), row])
  )
  const collections =
    technical.page_collections && typeof technical.page_collections === "object"
      ? (technical.page_collections as Record<string, Record<string, unknown>>)
      : {}

  const urls =
    requested.length > 0
      ? requested
      : Array.from(
          new Set([
            ...successful,
            ...failed,
            ...Object.keys(collections),
            asString(audit?.url),
          ].filter(Boolean))
        )

  return urls.map((url) => {
    const outcome = outcomeByUrl.get(url)
    const collection = collections[url]
    let status: PageScanPageRow["status"] = "pending"
    if (failed.has(url) || outcome?.ok === false) status = "could_not_check"
    else if (successful.has(url) || outcome?.ok === true) status = "checked"
    const scenarioCountRaw = outcome?.scenario_count
    let scenarioCount: number | null = null
    if (scenarioCountRaw != null && Number.isFinite(Number(scenarioCountRaw))) {
      scenarioCount = Number(scenarioCountRaw)
    } else if (Array.isArray(collection?.scenarios)) {
      scenarioCount = (collection?.scenarios as unknown[]).length
    }
    return {
      url,
      status,
      scenarioCount,
      mode: outcome?.mode != null ? asString(outcome.mode) : null,
    }
  })
}

export function readPageScanDisclaimer(
  audit: PageScanAuditLike | null | undefined
): string {
  const fromEvidence = audit?.evidence_summary?.page_scan_disclaimer
  if (typeof fromEvidence === "string" && fromEvidence.trim()) {
    return fromEvidence.trim()
  }
  return (
    "Runtime browser assessment of the pages you selected only. " +
    "This is not a full-site Deep Scan — undeclared pages were not discovered or checked."
  )
}

export function readPageScanVerificationSummary(
  audit: PageScanAuditLike | null | undefined
): PageScanVerificationSummary {
  const coverage = readPageScanCoverageSummary(audit)
  const completenessStatus = readPageScanCompletenessStatus(audit)
  const validationStatus = readPageScanValidationStatus(audit)
  const exactValidationRun =
    coverage?.exact_validation_run === true ||
    audit?.evidence_summary?.exact_validation_run === true
  const passRaw =
    coverage?.exact_validation_pass ?? audit?.evidence_summary?.exact_validation_pass
  let exactValidationPass: boolean | null = null
  if (passRaw === true) exactValidationPass = true
  else if (passRaw === false) exactValidationPass = false
  const pageRows = readPageScanPageRows(audit)
  const declared =
    readCoverageNumber(coverage, "urls_declared") ??
    (pageRows.length > 0 ? pageRows.length : null)
  const checked =
    readCoverageNumber(coverage, "urls_checked") ??
    pageRows.filter((row) => row.status === "checked").length
  const failed =
    readCoverageNumber(coverage, "urls_failed") ??
    pageRows.filter((row) => row.status === "could_not_check").length

  const journeys = Array.isArray(audit?.technical_details?.journeys)
    ? (audit?.technical_details?.journeys as unknown[])
    : []
  const journeysCompleted =
    readCoverageNumber(coverage, "journeys_completed") ??
    readCoverageNumber(coverage, "journeys_terminal")
  let journeyLine: string | null = null
  if (journeys.length > 0 || journeysCompleted != null) {
    journeyLine = `Journey — configured: ${journeys.length ?? 0} · completed: ${
      journeysCompleted ?? "—"
    }`
  }

  return {
    completenessStatus,
    completenessLabel: formatPageScanCompletenessLabel(completenessStatus),
    validationStatus,
    validationLabel: formatPageScanValidationLabel(validationStatus),
    exactValidationRun,
    exactValidationPass,
    disclaimer: readPageScanDisclaimer(audit),
    scopeLine: `Selected pages only — found: ${declared ?? "—"} · checked: ${
      checked ?? "—"
    } · could not check: ${failed ?? "—"}`,
    coverage,
    pageRows,
    journeyLine,
    isPartial: completenessStatus === "partial" || completenessStatus === "failed",
  }
}

export function buildPageScanExportSummary(
  audit: PageScanAuditLike | null | undefined
): PageScanExportSummary | null {
  if (!isPageScanAuditData(audit)) return null
  const verification = readPageScanVerificationSummary(audit)
  const coverage = verification.coverage
  return {
    completenessStatus: verification.completenessStatus,
    completenessLabel: verification.completenessLabel,
    validationStatus: verification.validationStatus,
    validationLabel: verification.validationLabel,
    disclaimer: verification.disclaimer,
    urlsDeclared:
      readCoverageNumber(coverage, "urls_declared") ?? verification.pageRows.length,
    urlsChecked:
      readCoverageNumber(coverage, "urls_checked") ??
      verification.pageRows.filter((r) => r.status === "checked").length,
    urlsFailed:
      readCoverageNumber(coverage, "urls_failed") ??
      verification.pageRows.filter((r) => r.status === "could_not_check").length,
    pageRows: verification.pageRows,
    partialWarning: verification.isPartial
      ? "PARTIAL RESULTS — selected-page coverage is incomplete; this is not a full-site audit."
      : null,
  }
}

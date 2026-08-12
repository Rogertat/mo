import { asString } from "@/lib/as-string"
/** Deep Scan results helpers — coverage, badges, export (Phase 7 / G-070–G-075). */

export type DeepScanAuditLike = {
  url?: string | null
  id?: number | null
  evidence_summary?: Record<string, unknown> | null
  technical_details?: Record<string, unknown> | null
}

export type DeepScanCompletenessStatus =
  | "complete"
  | "partial"
  | "failed"
  | "pending"

export type DeepScanValidationStatus =
  | "no_issues"
  | "issues_found"
  | "not_run"
  | "failed"
  | "pending"

export type DeepScanBadgeVariant =
  | "completed"
  | "pending"
  | "failed"
  | "default"
  | "secondary"

export type DeepScanSkippedItem = {
  type?: string
  url?: string
  reason?: string
  message?: string
}

export type DeepScanCoverageSummary = Record<string, unknown> & {
  scan_type?: string
  completeness_status?: string
  validation_status?: string
  urls_declared?: number
  urls_checked?: number
  urls_completed?: number
  urls_failed?: number
  urls_skipped?: number
  urls_discovered?: number
  interactions_discovered?: number
  interactions_eligible?: number
  interactions_attempted?: number
  interactions_observed?: number
  interactions_terminal?: number
  interactions_skipped?: number
  interaction_failures?: number
  journeys_total?: number
  journeys_terminal?: number
  journeys_completed?: number
  exact_validation_run?: boolean
  exact_validation_pass?: boolean | null
  frontier_empty?: boolean
  inventory_truncated?: boolean
  deadline_exceeded?: boolean
  discovery_status?: string
  discovery_max_pages?: number
  requested_page_target?: number
  pages_completed?: number
  pages_timed_out?: number
  pages_failed?: number
  pages_deferred?: number
  skipped_items?: DeepScanSkippedItem[]
}

export type DeepScanVerificationSummary = {
  completenessStatus: DeepScanCompletenessStatus
  completenessLabel: string
  validationStatus: DeepScanValidationStatus
  validationLabel: string
  exactValidationRun: boolean
  exactValidationPass: boolean | null
  disclaimer: string
  coverage: DeepScanCoverageSummary | null
  skippedItems: DeepScanSkippedItem[]
  statLines: string[]
  inventoryCacheLine: string | null
  isPartial: boolean
}

export type DeepScanExportSummary = {
  completenessStatus: DeepScanCompletenessStatus
  completenessLabel: string
  validationStatus: DeepScanValidationStatus
  validationLabel: string
  exactValidationRun: boolean
  exactValidationPass: boolean | null
  disclaimer: string
  urlsDeclared: number | null
  urlsChecked: number | null
  urlsFailed: number | null
  urlsSkipped: number | null
  interactionsDiscovered: number | null
  interactionsTerminal: number | null
  interactionsSkipped: number | null
  interactionFailures: number | null
  journeysTotal: number | null
  journeysCompleted: number | null
  inventoryCacheHit: boolean | null
  inventoryCacheSeeded: number | null
  skippedItems: DeepScanSkippedItem[]
  partialWarning: string | null
}

function readCoverageNumber(
  coverage: DeepScanCoverageSummary | null,
  key: string
): number | null {
  if (!coverage) return null
  const value = Number(coverage[key])
  return Number.isFinite(value) ? value : null
}

export function isDeepScanAuditData(audit: DeepScanAuditLike | null | undefined): boolean {
  if (!audit) return false
  const evidenceScanType = asString(audit.evidence_summary?.scan_type)
    .trim()
    .toLowerCase()
  const technicalScanType = asString(audit.technical_details?.scan_type)
    .trim()
    .toLowerCase()
  return evidenceScanType === "deep_scan" || technicalScanType === "deep_scan"
}

export function readDeepScanCoverageSummary(
  audit: DeepScanAuditLike | null | undefined
): DeepScanCoverageSummary | null {
  const fromEvidence = audit?.evidence_summary?.coverage_summary
  if (fromEvidence && typeof fromEvidence === "object") {
    return fromEvidence as DeepScanCoverageSummary
  }
  const fromTechnical = audit?.technical_details?.coverage_summary
  if (fromTechnical && typeof fromTechnical === "object") {
    return fromTechnical as DeepScanCoverageSummary
  }
  return null
}

export function normalizeDeepScanValidationStatus(
  value: unknown,
  audit?: DeepScanAuditLike | null
): DeepScanValidationStatus {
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
  if (normalized === "pending" || !normalized) {
    const coverage = readDeepScanCoverageSummary(audit)
    if (coverage?.exact_validation_run === true) {
      return coverage.exact_validation_pass === true ? "no_issues" : "issues_found"
    }
    return "not_run"
  }
  return "not_run"
}

export function readDeepScanCompletenessStatus(
  audit: DeepScanAuditLike | null | undefined
): DeepScanCompletenessStatus {
  const raw = asString(audit?.evidence_summary?.completeness_status)
    .trim()
    .toLowerCase()
  if (raw === "complete" || raw === "partial" || raw === "failed") {
    return raw
  }
  const coverage = readDeepScanCoverageSummary(audit)
  const fromCoverage = asString(coverage?.completeness_status)
    .trim()
    .toLowerCase()
  if (fromCoverage === "complete" || fromCoverage === "partial" || fromCoverage === "failed") {
    return fromCoverage
  }
  return raw === "pending" || !raw ? "pending" : "partial"
}

export function readDeepScanValidationStatus(
  audit: DeepScanAuditLike | null | undefined
): DeepScanValidationStatus {
  return normalizeDeepScanValidationStatus(
    audit?.evidence_summary?.validation_status ??
      readDeepScanCoverageSummary(audit)?.validation_status,
    audit
  )
}

export function formatDeepScanCompletenessLabel(
  status: DeepScanCompletenessStatus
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

export function formatDeepScanValidationLabel(
  status: DeepScanValidationStatus
): string {
  switch (status) {
    case "no_issues":
      return "No issues"
    case "issues_found":
      return "Issues found"
    case "failed":
      return "Validation failed"
    case "not_run":
      return "Not run"
    default:
      return "Not run"
  }
}

export function deepScanCompletenessBadgeVariant(
  status: DeepScanCompletenessStatus
): DeepScanBadgeVariant {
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

export function deepScanValidationBadgeVariant(
  status: DeepScanValidationStatus
): DeepScanBadgeVariant {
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

export function readDeepScanSkippedItems(
  audit: DeepScanAuditLike | null | undefined
): DeepScanSkippedItem[] {
  const coverage = readDeepScanCoverageSummary(audit)
  const fromCoverage = coverage?.skipped_items
  if (Array.isArray(fromCoverage)) {
    return fromCoverage.filter((item) => item && typeof item === "object")
  }
  const fromEvidence = audit?.evidence_summary?.skipped_items
  if (Array.isArray(fromEvidence)) {
    return fromEvidence.filter((item): item is DeepScanSkippedItem => Boolean(item) && typeof item === "object")
  }
  return []
}

export function readDeepScanInventoryCache(
  audit: DeepScanAuditLike | null | undefined
): { hit: boolean; seededUrls: number; invalidationReason: string } | null {
  const technical = audit?.technical_details
  if (!technical || typeof technical !== "object") return null
  const reconciliation =
    technical.inventory_reconciliation ??
    technical.discovery_meta
  if (!reconciliation || typeof reconciliation !== "object") {
    const direct = technical.inventory_cache
    if (!direct || typeof direct !== "object") return null
    const hit = Boolean((direct as Record<string, unknown>).hit)
    const seeded = Number((direct as Record<string, unknown>).seeded_urls)
    return {
      hit,
      seededUrls: Number.isFinite(seeded) ? seeded : 0,
      invalidationReason: asString((direct as Record<string, unknown>).invalidation_reason),
    }
  }
  const cache = (reconciliation as Record<string, unknown>).inventory_cache
  if (!cache || typeof cache !== "object") return null
  const hit = Boolean((cache as Record<string, unknown>).hit)
  const seeded = Number((cache as Record<string, unknown>).seeded_urls)
  return {
    hit,
    seededUrls: Number.isFinite(seeded) ? seeded : 0,
    invalidationReason: asString((cache as Record<string, unknown>).invalidation_reason),
  }
}

export function buildDeepScanCoverageStatLines(
  audit: DeepScanAuditLike | null | undefined
): string[] {
  const coverage = readDeepScanCoverageSummary(audit)
  if (!coverage) return []
  const lines: string[] = []
  const declared =
    readCoverageNumber(coverage, "urls_declared") ??
    readCoverageNumber(coverage, "urls_checked")
  const checked =
    readCoverageNumber(coverage, "urls_checked") ??
    readCoverageNumber(coverage, "urls_completed")
  const failed = readCoverageNumber(coverage, "urls_failed")
  const skipped = readCoverageNumber(coverage, "urls_skipped")
  if (declared != null || checked != null) {
    lines.push(
      `Pages — found: ${declared ?? "—"} · checked: ${checked ?? "—"}` +
        (failed != null ? ` · could not check: ${failed}` : "") +
        (skipped != null ? ` · skipped: ${skipped}` : "")
    )
  }
  const pagesTimedOut = readCoverageNumber(coverage, "pages_timed_out")
  const pagesDeferred = readCoverageNumber(coverage, "pages_deferred")
  const pagesCompleted = readCoverageNumber(coverage, "pages_completed")
  if (pagesCompleted != null || pagesTimedOut != null || pagesDeferred != null) {
    lines.push(
      `Page ledger — completed: ${pagesCompleted ?? "—"}` +
        (pagesTimedOut != null ? ` · timed out: ${pagesTimedOut}` : "") +
        (pagesDeferred != null ? ` · deferred: ${pagesDeferred}` : "")
    )
  }
  if (coverage.inventory_truncated === true || coverage.deadline_exceeded === true) {
    const cap = readCoverageNumber(coverage, "discovery_max_pages")
    const discoveryStatus = asString(coverage.discovery_status).trim()
    const reason =
      coverage.deadline_exceeded === true
        ? "Discovery budget exceeded"
        : "Inventory truncated at discovery cap"
    lines.push(
      cap != null
        ? `${reason} (${cap} pages)${discoveryStatus ? ` · status: ${discoveryStatus}` : ""} — not whole-site.`
        : `${reason}${discoveryStatus ? ` · status: ${discoveryStatus}` : ""} — not whole-site.`
    )
  }
  const discovered = readCoverageNumber(coverage, "interactions_discovered")
  const terminal = readCoverageNumber(coverage, "interactions_terminal")
  const interactionSkipped = readCoverageNumber(coverage, "interactions_skipped")
  const interactionFailures = readCoverageNumber(coverage, "interaction_failures")
  if (discovered != null || terminal != null) {
    lines.push(
      `Interactions — found: ${discovered ?? "—"} · checked: ${terminal ?? "—"}` +
        (interactionSkipped != null
          ? ` · not checked for safety: ${interactionSkipped}`
          : "") +
        (interactionFailures != null ? ` · issues: ${interactionFailures}` : "")
    )
  }
  const journeysTotal = readCoverageNumber(coverage, "journeys_total")
  const journeysCompleted =
    readCoverageNumber(coverage, "journeys_completed") ??
    readCoverageNumber(coverage, "journeys_terminal")
  if (journeysTotal != null || journeysCompleted != null) {
    lines.push(
      `Journeys — configured: ${journeysTotal ?? "—"} · completed: ${journeysCompleted ?? "—"}`
    )
  }
  return lines
}

export function readDeepScanDisclaimer(
  audit: DeepScanAuditLike | null | undefined
): string {
  const fromEvidence = audit?.evidence_summary?.deep_scan_disclaimer
  if (typeof fromEvidence === "string" && fromEvidence.trim()) {
    return fromEvidence.trim()
  }
  const truncated =
    audit?.evidence_summary?.inventory_truncated === true ||
    readDeepScanCoverageSummary(audit)?.inventory_truncated === true
  const deadline =
    audit?.evidence_summary?.deadline_exceeded === true ||
    readDeepScanCoverageSummary(audit)?.deadline_exceeded === true
  if (deadline || truncated) {
    return (
      "PARTIAL — discovery hit a budget or page cap; audited discovered pages only, " +
      "not the whole site. Raise AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S / max pages to cover more."
    )
  }
  return (
    "Runtime browser assessment of declared pages, eligible interactions, and journeys. " +
    "Partial coverage means some items were skipped, failed, or excluded for safety."
  )
}

export function readDeepScanVerificationSummary(
  audit: DeepScanAuditLike | null | undefined
): DeepScanVerificationSummary {
  const coverage = readDeepScanCoverageSummary(audit)
  const completenessStatus = readDeepScanCompletenessStatus(audit)
  const validationStatus = readDeepScanValidationStatus(audit)
  const exactValidationRun =
    coverage?.exact_validation_run === true ||
    audit?.evidence_summary?.exact_validation_run === true
  const passRaw =
    coverage?.exact_validation_pass ?? audit?.evidence_summary?.exact_validation_pass
  let exactValidationPass: boolean | null = null
  if (passRaw === true) exactValidationPass = true
  else if (passRaw === false) exactValidationPass = false
  const cache = readDeepScanInventoryCache(audit)
  let inventoryCacheLine: string | null = null
  if (cache) {
    if (cache.hit) {
      const plural = cache.seededUrls === 1 ? "" : "s"
      inventoryCacheLine = `URL inventory cache reused (${cache.seededUrls} seeded URL${plural}). New pages are still discovered via rendered crawl.`
    } else if (cache.invalidationReason) {
      inventoryCacheLine = `URL inventory cache missed (${cache.invalidationReason}).`
    }
  }
  const inventoryTruncated =
    audit?.evidence_summary?.inventory_truncated === true ||
    coverage?.inventory_truncated === true
  const deadlineExceeded =
    audit?.evidence_summary?.deadline_exceeded === true ||
    coverage?.deadline_exceeded === true

  return {
    completenessStatus,
    completenessLabel: formatDeepScanCompletenessLabel(completenessStatus),
    validationStatus,
    validationLabel: formatDeepScanValidationLabel(validationStatus),
    exactValidationRun,
    exactValidationPass,
    disclaimer: readDeepScanDisclaimer(audit),
    coverage,
    skippedItems: readDeepScanSkippedItems(audit),
    statLines: buildDeepScanCoverageStatLines(audit),
    inventoryCacheLine,
    isPartial:
      completenessStatus === "partial" ||
      completenessStatus === "failed" ||
      inventoryTruncated ||
      deadlineExceeded,
  }
}

export function buildDeepScanExportSummary(
  audit: DeepScanAuditLike | null | undefined
): DeepScanExportSummary | null {
  if (!isDeepScanAuditData(audit)) return null
  const verification = readDeepScanVerificationSummary(audit)
  const coverage = verification.coverage
  const cache = readDeepScanInventoryCache(audit)
  let partialWarning: string | null = null
  if (verification.isPartial) {
    const truncated =
      verification.coverage?.inventory_truncated === true ||
      audit?.evidence_summary?.inventory_truncated === true
    const deadline =
      verification.coverage?.deadline_exceeded === true ||
      audit?.evidence_summary?.deadline_exceeded === true
    partialWarning =
      deadline || truncated
        ? "PARTIAL RESULTS — discovery was capped or hit a budget; this export does not claim whole-site coverage."
        : "PARTIAL RESULTS — this export does not claim full site coverage."
  }
  return {
    completenessStatus: verification.completenessStatus,
    completenessLabel: verification.completenessLabel,
    validationStatus: verification.validationStatus,
    validationLabel: verification.validationLabel,
    exactValidationRun: verification.exactValidationRun,
    exactValidationPass: verification.exactValidationPass,
    disclaimer: verification.disclaimer,
    urlsDeclared:
      readCoverageNumber(coverage, "urls_declared") ??
      readCoverageNumber(coverage, "urls_checked"),
    urlsChecked:
      readCoverageNumber(coverage, "urls_checked") ??
      readCoverageNumber(coverage, "urls_completed"),
    urlsFailed: readCoverageNumber(coverage, "urls_failed"),
    urlsSkipped: readCoverageNumber(coverage, "urls_skipped"),
    interactionsDiscovered: readCoverageNumber(coverage, "interactions_discovered"),
    interactionsTerminal: readCoverageNumber(coverage, "interactions_terminal"),
    interactionsSkipped: readCoverageNumber(coverage, "interactions_skipped"),
    interactionFailures: readCoverageNumber(coverage, "interaction_failures"),
    journeysTotal: readCoverageNumber(coverage, "journeys_total"),
    journeysCompleted:
      readCoverageNumber(coverage, "journeys_completed") ??
      readCoverageNumber(coverage, "journeys_terminal"),
    inventoryCacheHit: cache ? cache.hit : null,
    inventoryCacheSeeded: cache ? cache.seededUrls : null,
    skippedItems: verification.skippedItems,
    partialWarning,
  }
}

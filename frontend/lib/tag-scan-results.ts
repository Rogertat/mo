import { asString, firstString } from "@/lib/as-string"
import {
  buildIssueRowKey,
  type AuditTableRow,
  type JohariFilter,
} from "@/lib/audit-results-filters"
import { parserPlatformLabel, readTagScanPlatform } from "@/lib/platform-display"
import { scenarioStatusDisplayLabel } from "@/lib/scenario-status-display"

export type TagScanClassification =
  | "mapped"
  | "missing"
  | "ambiguous"
  | "unsupported"
  | "not_applicable"
  | "observed"

export type TagScanMappingItem = {
  item_id?: string
  interaction_type?: string
  tracking_event?: string
  classification: TagScanClassification | string
  confidence?: string
  reason_code?: string
  source_refs?: Array<Record<string, unknown>>
  expected?: Record<string, unknown>
  observed?: Record<string, unknown>
  platform?: string
  xdr_item?: string
  matched_rule_id?: string | null
  matched_rule_name?: string | null
}

export type TagScanDraftBlueprint = {
  project_title?: string
  project_platform?: string
  project_domain?: string
  goals?: Array<Record<string, unknown>>
  draft_meta?: Record<string, unknown>
}

export type TagScanAuditLike = {
  url?: string | null
  id?: number | null
  evidence_summary?: Record<string, unknown> | null
  technical_details?: Record<string, unknown> | null
}

const TAG_SCAN_CATEGORY = "Tag Scan Configuration"

const INTERACTION_TYPE_LABELS: Record<string, string> = {
  pageload: "Page Load",
  page_load: "Page Load",
  libraryloaded: "Page Load",
  library_loaded: "Page Load",
  domready: "Page Load",
  click: "Click",
  scroll: "Scroll",
  form: "Form",
  form_submit: "Form Submit",
  submit: "Form Submit",
  search: "Search",
  video: "Video",
  custom: "Custom",
  unknown: "Unclassified",
}

export function isTagScanAuditData(audit: TagScanAuditLike | null | undefined): boolean {
  if (!audit) return false
  const evidenceScanType = asString(audit.evidence_summary?.scan_type)
    .trim()
    .toLowerCase()
  const technicalScanType = asString(audit.technical_details?.scan_type)
    .trim()
    .toLowerCase()
  return evidenceScanType === "tag_scan" || technicalScanType === "tag_scan"
}

export function tagScanClassificationToScenarioStatus(
  classification: string | undefined | null
): string {
  switch (asString(classification).toLowerCase()) {
    case "mapped":
    case "observed":
      return "PASS"
    case "missing":
      return "FAIL"
    case "ambiguous":
    case "unsupported":
      return "WARN"
    case "not_applicable":
      return "INFO"
    default:
      return "WARN"
  }
}

export function tagScanClassificationToIssueLabel(
  classification: string | undefined | null
): string {
  return scenarioStatusDisplayLabel(
    tagScanClassificationToScenarioStatus(classification)
  )
}

export function formatTagScanInteractionType(raw: string | undefined | null): string {
  const value = asString(raw)
  if (!value) return "Unclassified"
  const normalized = value.toLowerCase().replace(/\s+/g, "_")
  return INTERACTION_TYPE_LABELS[normalized] ?? value
}

/** Metadata column for Tag Scan — interaction-specific context is not applicable. */
export const TAG_SCAN_METADATA_LABEL = "Not Applicable"

/** Technical Fix column — Tag Scan does not generate remediation steps. */
export const TAG_SCAN_TECHNICAL_FIX_LABEL = "Not Applicable"

export function formatTagScanMetadata(_item?: TagScanMappingItem): string {
  return TAG_SCAN_METADATA_LABEL
}

export function formatTagScanTechnicalFix(
  _item?: TagScanMappingItem,
  _platform?: string | null,
): string {
  return TAG_SCAN_TECHNICAL_FIX_LABEL
}

function formatObservedInventoryDetail(
  trackingEvent: string,
  ruleName: string
): string {
  if (ruleName || (trackingEvent && !/blueprint not configured|no container rules/i.test(trackingEvent))) {
    const label = ruleName || trackingEvent
    return (
      `Current: recovered deployed configuration for \`${label}\`. ` +
      "No XDR blueprint was configured, so this is observed inventory only " +
      "(not a mapping error). Expected: save the Tag Scan draft blueprint or " +
      "Define Goals, then re-run Tag Scan to classify mapped vs missing."
    )
  }
  return (
    "Current: Tag Scan completed container discovery/parse, but this project has no XDR " +
    "blueprint configured. Showing inventory only — not mapping errors. " +
    "Expected: save a draft blueprint from Tag Scan or Define Goals, then re-run."
  )
}

function formatMappedDetail(trackingEvent: string, ruleName: string): string {
  const current = ruleName
    ? `the ${ruleName} rule/action chain aligns with the expected ${trackingEvent} mapping`
    : `recoverable deployed configuration aligns with the expected ${trackingEvent} mapping`
  return `Current: ${current}.`
}

function formatAmbiguousDetail(trackingEvent: string, ruleName: string): string {
  const current = ruleName
    ? `a ${ruleName} rule candidate was detected, but the deployed artifact does not expose enough structure to confirm the expected mapping confidently`
    : "some configuration evidence exists, but the deployed artifact is too opaque to confirm the expected mapping confidently"
  return `Current: ${current}. Expected: a recoverable event/action mapping for \`${trackingEvent}\`.`
}

export function formatTagScanDetail(item: TagScanMappingItem): string {
  const trackingEvent =
    firstString(item.tracking_event, item.xdr_item, item.item_id) || "this interaction"
  const ruleName = item.matched_rule_name ?? readObservedRuleName(item)
  const classification = asString(item.classification).toLowerCase()
  const reason = asString(item.reason_code)

  if (reason === "no_xdr_expectations" || classification === "observed") {
    return formatObservedInventoryDetail(trackingEvent, ruleName)
  }
  if (classification === "mapped") {
    return formatMappedDetail(trackingEvent, ruleName)
  }
  if (classification === "missing") {
    return (
      `Current: no recoverable rule/action combination was found for \`${trackingEvent}\`. ` +
      `Expected: a deployed rule that maps this interaction to the configured tracking event.`
    )
  }
  if (classification === "ambiguous" || classification === "unsupported") {
    return formatAmbiguousDetail(trackingEvent, ruleName)
  }
  if (classification === "not_applicable") {
    return (
      `Current: no matching configured interaction was exposed in the deployed artifact for this scope. ` +
      `Expected: none if ${trackingEvent} is not intentionally part of the selected platform scope.`
    )
  }
  return "—"
}

function readObservedRuleName(item: TagScanMappingItem): string {
  const observed = item.observed
  if (observed && typeof observed === "object") {
    const name = observed.matched_rule_name
    if (typeof name === "string" && name.trim()) return name.trim()
  }
  return ""
}

export function readTagScanMappingItems(
  audit: TagScanAuditLike | null | undefined
): TagScanMappingItem[] {
  const technical = audit?.technical_details
  if (!technical || typeof technical !== "object") return []

  const tagScan = technical.tag_scan
  if (!tagScan || typeof tagScan !== "object") return []

  const mapping = (tagScan as Record<string, unknown>).mapping
  if (!mapping || typeof mapping !== "object") return []

  const items = (mapping as Record<string, unknown>).items
  if (!Array.isArray(items)) return []

  return items.filter(
    (item): item is TagScanMappingItem =>
      Boolean(item) && typeof item === "object" && "classification" in item
  )
}

export function readTagScanCoverageSummary(
  audit: TagScanAuditLike | null | undefined
): Record<string, unknown> | null {
  const summary = audit?.evidence_summary?.coverage_summary
  return summary && typeof summary === "object"
    ? (summary as Record<string, unknown>)
    : null
}

export type TagScanCompletenessStatus =
  | "complete"
  | "partial"
  | "failed"
  | "pending"
  | "awaiting_blueprint"

export type TagScanValidationStatus =
  | "no_issues"
  | "issues_found"
  | "not_run"
  | "failed"
  | "pending"

export type TagScanSkippedItem = {
  type?: string
  url?: string
  reason?: string
  message?: string
}

export type TagScanVerificationSummary = {
  completenessStatus: TagScanCompletenessStatus
  completenessLabel: string
  validationStatus: TagScanValidationStatus
  validationLabel: string
  exactValidationRun: boolean
  exactValidationPass: boolean | null
  validationIssueCount: number | null
  disclaimer: string
  coverage: Record<string, unknown> | null
  skippedItems: TagScanSkippedItem[]
  statLines: string[]
}

function readCoverageNumber(
  coverage: Record<string, unknown> | null,
  key: string
): number | null {
  if (!coverage) return null
  const value = Number(coverage[key])
  return Number.isFinite(value) ? value : null
}

export function normalizeTagScanValidationStatus(
  value: unknown,
  audit?: TagScanAuditLike | null
): TagScanValidationStatus {
  const normalized = asString(value).toLowerCase()
  if (normalized === "valid") return "no_issues"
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
    const coverage = readTagScanCoverageSummary(audit)
    if (coverage?.exact_validation_run === true) {
      return coverage.exact_validation_pass === true ? "no_issues" : "issues_found"
    }
    return "not_run"
  }
  return "not_run"
}

export function readTagScanCompletenessStatus(
  audit: TagScanAuditLike | null | undefined
): TagScanCompletenessStatus {
  const raw = asString(audit?.evidence_summary?.completeness_status)
    .trim()
    .toLowerCase()
  if (
    raw === "complete" ||
    raw === "partial" ||
    raw === "failed" ||
    raw === "awaiting_blueprint"
  ) {
    return raw
  }
  return raw === "pending" || !raw ? "pending" : "partial"
}

export function readTagScanValidationStatus(
  audit: TagScanAuditLike | null | undefined
): TagScanValidationStatus {
  return normalizeTagScanValidationStatus(
    audit?.evidence_summary?.validation_status,
    audit
  )
}

export function formatTagScanCompletenessLabel(
  status: TagScanCompletenessStatus
): string {
  switch (status) {
    case "complete":
      return "Scan complete"
    case "partial":
      return "Completed with gaps"
    case "failed":
      return "Could not complete"
    case "awaiting_blueprint":
      return "Configure XDR to enable mapping"
    default:
      return "Scan in progress"
  }
}

export function formatTagScanValidationLabel(
  status: TagScanValidationStatus
): string {
  switch (status) {
    case "no_issues":
      return "No issues in checked scope"
    case "issues_found":
      return "Issues found"
    case "not_run":
      return "Validation not applicable"
    case "failed":
      return "Validation could not run"
    default:
      return "Validation pending"
  }
}

export type TagScanBadgeVariant =
  | "completed"
  | "pending"
  | "failed"
  | "running"
  | "inactive"

export function tagScanCompletenessBadgeVariant(
  status: TagScanCompletenessStatus
): TagScanBadgeVariant {
  switch (status) {
    case "complete":
      return "completed"
    case "partial":
      return "pending"
    case "failed":
      return "failed"
    case "awaiting_blueprint":
      return "running"
    default:
      return "inactive"
  }
}

export function tagScanValidationBadgeVariant(
  status: TagScanValidationStatus
): TagScanBadgeVariant {
  switch (status) {
    case "no_issues":
      return "completed"
    case "issues_found":
      return "pending"
    case "failed":
      return "failed"
    case "not_run":
      return "inactive"
    default:
      return "inactive"
  }
}

export function readTagScanSkippedItems(
  audit: TagScanAuditLike | null | undefined
): TagScanSkippedItem[] {
  const coverage = readTagScanCoverageSummary(audit)
  const raw = coverage?.skipped_items
  if (!Array.isArray(raw)) return []
  return raw
    .filter((item): item is TagScanSkippedItem => Boolean(item) && typeof item === "object")
    .map((item) => ({
      type: typeof item.type === "string" ? item.type : undefined,
      url: typeof item.url === "string" ? item.url : undefined,
      reason: typeof item.reason === "string" ? item.reason : undefined,
      message: typeof item.message === "string" ? item.message : undefined,
    }))
}

function pushCoverageCountLine(
  lines: string[],
  coverage: Record<string, unknown>,
  key: string,
  label: string
): void {
  const value = readCoverageNumber(coverage, key)
  if (value != null) lines.push(`${label}: ${value}`)
}

function appendContainerFileStatLines(
  lines: string[],
  coverage: Record<string, unknown>
): void {
  const checked = readCoverageNumber(coverage, "container_files_checked")
  if (checked == null) return
  const parts = [`Container files checked: ${checked}`]
  const fetched = readCoverageNumber(coverage, "container_files_fetched")
  const failed = readCoverageNumber(coverage, "container_files_failed")
  if (fetched != null) parts.push(`fetched: ${fetched}`)
  if (failed != null && failed > 0) parts.push(`failed: ${failed}`)
  lines.push(parts.join(" · "))
}

function appendXdrItemStatLines(
  lines: string[],
  coverage: Record<string, unknown>
): void {
  const mapped = readCoverageNumber(coverage, "xdr_items_mapped")
  const missing = readCoverageNumber(coverage, "xdr_items_missing")
  const ambiguous = readCoverageNumber(coverage, "xdr_items_ambiguous")
  const unsupported = readCoverageNumber(coverage, "xdr_items_unsupported")
  const observed = readCoverageNumber(coverage, "xdr_items_observed")
  const xdrParts: string[] = []
  if (mapped != null) xdrParts.push(`mapped: ${mapped}`)
  if (missing != null) xdrParts.push(`missing: ${missing}`)
  if (ambiguous != null) xdrParts.push(`needs review: ${ambiguous}`)
  if (unsupported != null && unsupported > 0) xdrParts.push(`unsupported: ${unsupported}`)
  if (observed != null && observed > 0) xdrParts.push(`observed: ${observed}`)
  if (xdrParts.length > 0) lines.push(`XDR items — ${xdrParts.join(" · ")}`)
}

export function buildTagScanCoverageStatLines(
  audit: TagScanAuditLike | null | undefined
): string[] {
  const coverage = readTagScanCoverageSummary(audit)
  if (!coverage) return []

  const lines: string[] = []
  const platforms = coverage.platforms_detected_display ?? coverage.platforms_detected
  if (Array.isArray(platforms) && platforms.length > 0) {
    lines.push(`Platforms: ${platforms.map(String).join(", ")}`)
  }

  appendContainerFileStatLines(lines, coverage)
  pushCoverageCountLine(lines, coverage, "launch_rules_found", "Launch rules found")
  pushCoverageCountLine(lines, coverage, "gtm_tags_found", "GTM tags found")
  pushCoverageCountLine(lines, coverage, "aep_config_signals_found", "AEP config signals found")
  appendXdrItemStatLines(lines, coverage)

  const parseStatus = asString(coverage.parse_status)
  if (parseStatus) lines.push(`Parse status: ${parseStatus}`)
  return lines
}

export function readTagScanVerificationSummary(
  audit: TagScanAuditLike | null | undefined
): TagScanVerificationSummary {
  const coverage = readTagScanCoverageSummary(audit)
  const completenessStatus = readTagScanCompletenessStatus(audit)
  const validationStatus = readTagScanValidationStatus(audit)
  const exactValidationRun = coverage?.exact_validation_run === true
  let exactValidationPass: boolean | null = null
  if (coverage?.exact_validation_pass === true) exactValidationPass = true
  else if (coverage?.exact_validation_pass === false) exactValidationPass = false
  const evidenceIssueCount = Number(audit?.evidence_summary?.validation_issue_count)
  const coverageIssueCount = Number(coverage?.validation_issue_count)
  let validationIssueCount: number | null = null
  if (Number.isFinite(evidenceIssueCount)) validationIssueCount = evidenceIssueCount
  else if (Number.isFinite(coverageIssueCount)) validationIssueCount = coverageIssueCount

  return {
    completenessStatus,
    completenessLabel: formatTagScanCompletenessLabel(completenessStatus),
    validationStatus,
    validationLabel: formatTagScanValidationLabel(validationStatus),
    exactValidationRun,
    exactValidationPass,
    validationIssueCount,
    disclaimer: readTagScanDisclaimer(audit),
    coverage,
    skippedItems: readTagScanSkippedItems(audit),
    statLines: buildTagScanCoverageStatLines(audit),
  }
}

export type TagScanExportSummary = {
  completenessStatus: TagScanCompletenessStatus
  completenessLabel: string
  validationStatus: TagScanValidationStatus
  validationLabel: string
  exactValidationRun: boolean
  exactValidationPass: boolean | null
  disclaimer: string
  containerFilesChecked: number | null
  containerFilesFetched: number | null
  containerFilesFailed: number | null
  xdrItemsMapped: number | null
  xdrItemsMissing: number | null
  xdrItemsAmbiguous: number | null
  xdrItemsUnsupported: number | null
  xdrItemsObserved: number | null
  parseStatus: string | null
  skippedItems: TagScanSkippedItem[]
}

export function buildTagScanExportSummary(
  audit: TagScanAuditLike | null | undefined
): TagScanExportSummary | null {
  if (!isTagScanAuditData(audit)) return null
  const verification = readTagScanVerificationSummary(audit)
  const coverage = verification.coverage
  return {
    completenessStatus: verification.completenessStatus,
    completenessLabel: verification.completenessLabel,
    validationStatus: verification.validationStatus,
    validationLabel: verification.validationLabel,
    exactValidationRun: verification.exactValidationRun,
    exactValidationPass: verification.exactValidationPass,
    disclaimer: verification.disclaimer,
    containerFilesChecked: readCoverageNumber(coverage, "container_files_checked"),
    containerFilesFetched: readCoverageNumber(coverage, "container_files_fetched"),
    containerFilesFailed: readCoverageNumber(coverage, "container_files_failed"),
    xdrItemsMapped: readCoverageNumber(coverage, "xdr_items_mapped"),
    xdrItemsMissing: readCoverageNumber(coverage, "xdr_items_missing"),
    xdrItemsAmbiguous: readCoverageNumber(coverage, "xdr_items_ambiguous"),
    xdrItemsUnsupported: readCoverageNumber(coverage, "xdr_items_unsupported"),
    xdrItemsObserved: readCoverageNumber(coverage, "xdr_items_observed"),
    parseStatus:
      typeof coverage?.parse_status === "string" ? coverage.parse_status : null,
    skippedItems: verification.skippedItems,
  }
}

export function readTagScanDisclaimer(
  audit: TagScanAuditLike | null | undefined
): string {
  const fromEvidence = audit?.evidence_summary?.tag_scan_disclaimer
  if (typeof fromEvidence === "string" && fromEvidence.trim()) {
    return fromEvidence.trim()
  }
  return "Configuration assessment only — does not prove tags fired on live pages."
}

export function readTagScanDraftBlueprint(
  audit: TagScanAuditLike | null | undefined
): TagScanDraftBlueprint | null {
  const technical = audit?.technical_details
  if (!technical || typeof technical !== "object") return null
  const tagScan = technical.tag_scan
  if (!tagScan || typeof tagScan !== "object") return null
  const draft = (tagScan as Record<string, unknown>).draft_blueprint
  if (!draft || typeof draft !== "object") return null
  const goals = (draft as TagScanDraftBlueprint).goals
  if (!Array.isArray(goals) || goals.length === 0) return null
  return draft as TagScanDraftBlueprint
}

export function readTagScanDraftMetricCount(
  audit: TagScanAuditLike | null | undefined
): number {
  const draft = readTagScanDraftBlueprint(audit)
  const metaCount = Number(draft?.draft_meta?.metric_count)
  if (Number.isFinite(metaCount) && metaCount > 0) return metaCount
  const coverage = readTagScanCoverageSummary(audit)
  const fromCoverage = Number(coverage?.draft_metric_count)
  if (Number.isFinite(fromCoverage) && fromCoverage > 0) return fromCoverage
  return 0
}

export function buildTagScanUrlGroups(audit: TagScanAuditLike): Array<{
  url: string
  categories: Array<{
    category: string
    displayTitle: string
    groupStatus: string
    iterations: Array<Record<string, unknown>>
  }>
  allCategories: Array<{
    category: string
    displayTitle: string
    groupStatus: string
    iterations: Array<Record<string, unknown>>
  }>
}> {
  const url = asString(audit.url) || "Tag Scan entry URL"
  const items = readTagScanMappingItems(audit)
  const tagScanPlatform = readTagScanPlatform(audit)

  const iterations = items.map((item, index) => {
    const status = tagScanClassificationToScenarioStatus(item.classification)
    const trackingEvent =
      firstString(item.tracking_event, item.xdr_item, item.item_id) ||
      `item_${index + 1}`

    return {
      scenario_id: `tag_scan_${trackingEvent}_${index + 1}`,
      scenario_title: trackingEvent,
      status,
      source_url: url,
      details: formatTagScanDetail(item),
      ui_details: formatTagScanDetail(item),
      recommendation: formatTagScanTechnicalFix(),
      interaction_filter_key: null,
      element_metadata: {
        tag_scan: true,
        tag_scan_metadata_not_applicable: true,
        tag_scan_technical_fix_not_applicable: true,
      },
      heal_supported: false,
      tag_scan_item: item,
    }
  })

  const statusPriority: Record<string, number> = {
    ORPHAN: 4,
    FAIL: 3,
    WARN: 2,
    PASS: 1,
    INFO: 0,
  }
  const worst = iterations.reduce((acc, row) => {
    const status = asString(row.status) || "PASS"
    return (statusPriority[status] ?? 0) > (statusPriority[acc] ?? 0) ? status : acc
  }, "PASS")

  if (iterations.length === 0) {
    return [
      {
        url,
        categories: [],
        allCategories: [],
      },
    ]
  }

  const categoryBlock = {
    category: TAG_SCAN_CATEGORY,
    displayTitle: `${parserPlatformLabel(tagScanPlatform)} Tag Scan configuration assessment`,
    groupStatus: worst,
    iterations,
  }

  return [
    {
      url,
      categories: worst === "PASS" && iterations.length > 0 ? [] : [categoryBlock],
      allCategories: iterations.length > 0 ? [categoryBlock] : [],
    },
  ]
}

function iterationMatchesJohariFilter(rawStatus: string, johariFilter: JohariFilter): boolean {
  const status = asString(rawStatus).toUpperCase()
  if (johariFilter === "all") return true
  if (johariFilter === "open") return status === "PASS"
  if (johariFilter === "blind") return status === "WARN"
  if (johariFilter === "hiddenUnknown") return status === "FAIL"
  if (johariFilter === "orphan") return status === "ORPHAN"
  return true
}

export function buildTagScanTableRows(
  ug: { url?: string; allCategories?: unknown[] },
  johariFilter: JohariFilter
): AuditTableRow[] {
  const url = asString(ug?.url)
  const rows: AuditTableRow[] = []

  ;((ug.allCategories ?? []) as Array<{ category?: string; iterations?: unknown[] }>).forEach(
    (cat) => {
      const catName = String(cat?.category ?? TAG_SCAN_CATEGORY)
      ;((cat.iterations ?? []) as Array<Record<string, unknown>>).forEach((it, idx) => {
        const status = asString(it?.status)
        if (!iterationMatchesJohariFilter(status, johariFilter)) return

        const item = (it.tag_scan_item ?? {}) as TagScanMappingItem
        const scenarioId = it.scenario_id as string | undefined
        const scenarioTitle = it.scenario_title as string | undefined
        const issueTypeLabel = tagScanClassificationToIssueLabel(item.classification || status)
        const interactionType = formatTagScanInteractionType(
          item.interaction_type ??
            (item.expected?.event_trigger_type as string | undefined)
        )
        const trackingEvent =
          firstString(item.tracking_event, item.xdr_item, scenarioTitle) ||
          "—"
        const metadata = formatTagScanMetadata(item)
        const details = firstString(it.details, formatTagScanDetail(item))
        const technicalFix = formatTagScanTechnicalFix()

        rows.push({
          key: buildIssueRowKey(catName, scenarioId, scenarioTitle, idx),
          iterationIndex: idx,
          category: catName,
          scenario_id: scenarioId,
          scenario_title: scenarioTitle,
          status,
          details,
          raw_details: details,
          evidence: [],
          recommendation: technicalFix,
          interactionType,
          interactionFilterKey: null,
          issueTypeLabel,
          healPossibilityLabel: null,
          healChannelLabel: null,
          healConfidence: "partial",
          interaction: trackingEvent,
          metadata,
          element_metadata: {
            tag_scan: true,
            tag_scan_metadata_not_applicable: true,
            tag_scan_technical_fix_not_applicable: true,
          },
          heal_supported: false,
        })
      })
    }
  )

  return rows
}

export const TAG_SCAN_NOT_IN_SCOPE_LABEL = "Not in scope"

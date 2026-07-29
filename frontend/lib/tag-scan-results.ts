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
  const evidenceScanType = String(audit.evidence_summary?.scan_type || "")
    .trim()
    .toLowerCase()
  const technicalScanType = String(audit.technical_details?.scan_type || "")
    .trim()
    .toLowerCase()
  return evidenceScanType === "tag_scan" || technicalScanType === "tag_scan"
}

export function tagScanClassificationToScenarioStatus(
  classification: string | undefined | null
): string {
  switch (String(classification || "").trim().toLowerCase()) {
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
  const value = String(raw || "").trim()
  if (!value) return "Unclassified"
  const normalized = value.toLowerCase().replace(/\s+/g, "_")
  return INTERACTION_TYPE_LABELS[normalized] || value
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

export function formatTagScanDetail(item: TagScanMappingItem): string {
  const trackingEvent =
    String(item.tracking_event || item.xdr_item || item.item_id || "").trim() || "this interaction"
  const ruleName = item.matched_rule_name || readObservedRuleName(item)
  const classification = String(item.classification || "").toLowerCase()
  const reason = String(item.reason_code || "").trim()

  if (reason === "no_xdr_expectations" || classification === "observed") {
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

  if (classification === "mapped") {
    const current = ruleName
      ? `the ${ruleName} rule/action chain aligns with the expected ${trackingEvent} mapping`
      : `recoverable deployed configuration aligns with the expected ${trackingEvent} mapping`
    return `Current: ${current}.`
  }

  if (classification === "missing") {
    return (
      `Current: no recoverable rule/action combination was found for \`${trackingEvent}\`. ` +
      `Expected: a deployed rule that maps this interaction to the configured tracking event.`
    )
  }

  if (classification === "ambiguous" || classification === "unsupported") {
    const current = ruleName
      ? `a ${ruleName} rule candidate was detected, but the deployed artifact does not expose enough structure to confirm the expected mapping confidently`
      : "some configuration evidence exists, but the deployed artifact is too opaque to confirm the expected mapping confidently"
    return (
      `Current: ${current}. Expected: a recoverable event/action mapping for \`${trackingEvent}\`.`
    )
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

  const tagScan = (technical as Record<string, unknown>).tag_scan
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
  const tagScan = (technical as Record<string, unknown>).tag_scan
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
  const url = String(audit.url || "").trim() || "Tag Scan entry URL"
  const items = readTagScanMappingItems(audit)
  const tagScanPlatform = readTagScanPlatform(audit)

  const iterations = items.map((item, index) => {
    const status = tagScanClassificationToScenarioStatus(item.classification)
    const trackingEvent =
      String(item.tracking_event || item.xdr_item || item.item_id || "").trim() ||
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
    const status = String(row.status || "PASS").toUpperCase()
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
  const status = String(rawStatus || "").toUpperCase()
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
  const url = String(ug?.url || "")
  const rows: AuditTableRow[] = []

  ;((ug.allCategories || []) as Array<{ category?: string; iterations?: unknown[] }>).forEach(
    (cat) => {
      const catName = String(cat?.category || TAG_SCAN_CATEGORY)
      ;((cat.iterations || []) as Array<Record<string, unknown>>).forEach((it, idx) => {
        const status = String(it?.status ?? "")
        if (!iterationMatchesJohariFilter(status, johariFilter)) return

        const item = (it.tag_scan_item || {}) as TagScanMappingItem
        const scenarioId = it.scenario_id as string | undefined
        const scenarioTitle = it.scenario_title as string | undefined
        const issueTypeLabel = tagScanClassificationToIssueLabel(item.classification || status)
        const interactionType = formatTagScanInteractionType(
          item.interaction_type ||
            (item.expected?.event_trigger_type as string | undefined)
        )
        const trackingEvent =
          String(item.tracking_event || item.xdr_item || scenarioTitle || "").trim() ||
          "—"
        const metadata = formatTagScanMetadata(item)
        const details = String(it.details || formatTagScanDetail(item))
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

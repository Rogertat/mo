/**
 * Derives interaction columns and Technical Fix snippets for audit result rows (all sites).
 * Technical Fix is built from Define Goals metrics/dimensions when a project is linked.
 */

import {
  findGoalMetricByInteractionType,
  findMatchingGoalMetricForHeal,
  healRowMatchesMetricSpec,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import { getFilterKeyLabelSync, resolveInteractionFilterKeySync } from "@/lib/audit-interaction-filter-taxonomy"
import {
  contractToTechnicalFix,
  readExpectedContract,
  resolveAuditDeployPlatform,
  buildFallbackDataLayerFromFilterKey,
} from "@/lib/tracking-contract"
import type { AuditDeployPlatform } from "@/lib/tracking-contract"

export type GoalMetricSpec = {
  goalName: string
  kpiCategoryName: string
  kpiName: string
  metricId: number
  metricName: string
  eventName: string
  dimensions: Array<{ name: string; datalayerPaths: string[] }>
  eventPaths: string[]
  /** True when the metric template includes at least one Pageload-trigger event. */
  hasPageloadTrigger?: boolean
  /** Normalized event_trigger_type values from metric events. */
  triggerTypes?: Set<string>
}

export type AuditRowContext = {
  scenario_id?: string
  scenario_title?: string
  category?: string
  status?: string
  details?: string
  ui_details?: string
  evidence?: string[]
  recommendation?: string
  source_url?: string
  interaction_filter_key?: string | null
  element_metadata?: Record<string, unknown> | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  prescriptive_mode?: boolean
  gap_code?: string | null
  gap_details?: string[] | null
}

export type EnrichedAuditRow = {
  interactionType: string
  interaction: string
  metadata: string
  issueType: string
  technicalFix: string
  technicalFixAvailable: boolean
}

const CTA_SCENARIO_RE = /gtm_cta|aep_cta|button_click|cta_/i
const FORM_SCENARIO_RE = /form_start|form_submit|form_tracking|form_|gtm_form/i
const SCROLL_SCENARIO_RE = /scroll/i
const VIDEO_SCENARIO_RE = /video/i
const SEARCH_SCENARIO_RE = /search/i
const INTERNAL_CAMPAIGN_RE = /internal.?campaign|internalcampaign/i

const GA4_MISSING_PARAMS_CURRENT =
  "On this page load, the GA4 collect call does not include the required custom event parameters (ep.*)."

const GA4_MISSING_PARAMS_EXPECTED =
  "This GA4 collect call is missing custom event parameters (ep.*) such as page_location, page_title, or page_referrer."

/** Plain-language Detail column copy for known GA4 page-load scenarios. */
const AUDIT_DETAIL_UI_BY_SCENARIO: Record<string, string> = {
  ga4_events_without_parameters: GA4_MISSING_PARAMS_CURRENT,
  ga4_multiple_properties:
    "On this page load, more than one measurement ID is in use.",
  ga4_duplicate_events:
    "On this page load, more than one call is occurring for the same event.",
}

/** When ui_details echoes legacy engine text, prefer plain-language mapped copy. */
function shouldPreferMappedDetailOverUi(scenarioId: string, ui: string): boolean {
  const id = String(scenarioId || "").trim().toLowerCase()
  if (!ui) return true
  if (id === "ga4_events_without_parameters") {
    return /custom event parameter|ep\.\*/i.test(ui)
  }
  if (id === "ga4_multiple_properties") {
    return /measurement ID/i.test(ui)
  }
  if (id === "ga4_duplicate_events") {
    return /more than once|duplicate/i.test(ui)
  }
  return false
}

/** Read prescriptive gap_details from top-level row or element_metadata. */
export function readGapDetails(
  row: AuditRowContext | Record<string, unknown>
): string[] {
  const record = row as Record<string, unknown>
  const top = record.gap_details
  if (Array.isArray(top) && top.length) {
    return top.map((item) => String(item)).filter(Boolean)
  }
  const meta = record.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    const nested = (meta as Record<string, unknown>).gap_details
    if (Array.isArray(nested) && nested.length) {
      return nested.map((item) => String(item)).filter(Boolean)
    }
  }
  return []
}

/** Detail text shown in the audit results table (prefers ui_details, then scenario copy). */
export function getAuditDetailDisplay(
  scenarioId?: string,
  uiDetails?: string,
  details?: string,
  gapDetails?: string[]
): string {
  const gapJoined = (gapDetails || []).map((g) => String(g).trim()).filter(Boolean).join("\n")
  if (gapJoined) return gapJoined

  const id = String(scenarioId || "").trim().toLowerCase()
  const mapped = AUDIT_DETAIL_UI_BY_SCENARIO[id]
  const ui = String(uiDetails || "").trim()

  if (mapped && shouldPreferMappedDetailOverUi(id, ui)) {
    return mapped
  }
  if (ui) return ui
  if (mapped) return mapped

  const det = String(details || "").trim()
  if (!det) return "—"

  if (id === "ga4_events_without_parameters" && /custom event parameters|ep\.\*/i.test(det)) {
    return AUDIT_DETAIL_UI_BY_SCENARIO.ga4_events_without_parameters
  }
  if (id === "ga4_multiple_properties" && /measurement ID/i.test(det)) {
    return AUDIT_DETAIL_UI_BY_SCENARIO.ga4_multiple_properties
  }
  if (id === "ga4_duplicate_events" && /more than once|duplicate/i.test(det)) {
    return AUDIT_DETAIL_UI_BY_SCENARIO.ga4_duplicate_events
  }

  return det
}

/** Expected-state copy for Mistracked (WARN) Current vs Expected detail comparisons. */
const AUDIT_DETAIL_EXPECTED_BY_SCENARIO: Record<string, string> = {
  ga4_events_without_parameters: GA4_MISSING_PARAMS_EXPECTED,
  ga4_duplicate_events:
    "Each GA4 event should fire only once per page load.",
  ga4_multiple_properties:
    "A single intentional GA4 measurement ID should be in use (unless multi-property is deliberate).",
  scroll_depth_tracking:
    "All scroll depth milestones (25%, 50%, 75%, 100%) should be observed in GA4 payloads.",
}

function getExpectedDetailForScenario(
  scenarioId?: string,
  recommendation?: string
): string {
  const id = String(scenarioId || "").trim().toLowerCase()
  const mapped = AUDIT_DETAIL_EXPECTED_BY_SCENARIO[id]
  if (mapped) return mapped
  return String(recommendation || "").trim()
}

/**
 * Detail text for audit results table.
 * Mistracked (WARN) rows show Current vs Expected; other statuses use plain detail copy.
 */
export function getMistrackedDetailDisplay(
  scenarioId?: string,
  uiDetails?: string,
  details?: string,
  recommendation?: string,
  status?: string,
  gapDetails?: string[]
): string {
  const current = getAuditDetailDisplay(scenarioId, uiDetails, details, gapDetails)
  if (String(status || "").toUpperCase() !== "WARN") {
    return current
  }

  const expected = getExpectedDetailForScenario(scenarioId, recommendation)
  if (!expected) {
    return current
  }

  return `Current: ${current}\n\nExpected: ${expected}`
}

/** Parse `CTA "Label"` or similar from audit details/evidence. */
export function parseInteractionLabel(
  details?: string,
  evidence?: string[],
  scenarioTitle?: string,
  elementMetadata?: Record<string, unknown> | null
): string {
  const meta =
    elementMetadata && typeof elementMetadata === "object" ? elementMetadata : null
  const fromMeta = String(meta?.control_label || meta?.text || "").trim()
  if (fromMeta) return fromMeta.slice(0, 120)

  const sources = [
    String(details || ""),
    ...(evidence || []).map((e) => String(e)),
  ]
  for (const src of sources) {
    // Probe telemetry ("Tracking calls after interaction: 0") must not be parsed as a label.
    if (/tracking calls after interaction/i.test(src)) continue
    const cta = src.match(/\bCTA\s+"([^"]+)"/i)
    if (cta?.[1]?.trim()) return cta[1].trim()
    // Probe rows carry their control label as a "Control: <label>" evidence line.
    const control = src.match(/^Control:\s*(.+)$/im)
    if (control?.[1]?.trim()) return control[1].trim().slice(0, 120)
    const quoted = src.match(/(?:^|[\n•]\s*)Interaction:\s*(.+)$/im)
    if (quoted?.[1]?.trim()) return quoted[1].trim().slice(0, 120)
    const form = src.match(/\bform\s+"([^"]+)"/i)
    if (form?.[1]?.trim()) return form[1].trim()
  }

  const det = String(details || "")
  const bullet = det.match(/^•\s*Interaction:\s*(.+)$/im)
  if (bullet?.[1]?.trim()) return bullet[1].trim().slice(0, 120)

  const title = String(scenarioTitle || "").trim()
  // Never render an em dash in the Interaction column; fall back to scenario title.
  // (If we want to hide generic titles, do that in UI copy, not by blanking the label.)
  if (title) return title.slice(0, 120)
  return "Issue"
}

function isPageLoadAudit(scenarioId: string, category: string): boolean {
  return (
    scenarioId.startsWith("ga4_") ||
    scenarioId === "gtm_tag_presence" ||
    scenarioId === "gtm_library_validation" ||
    scenarioId === "gtm_error_detection" ||
    category.includes("tag presence") ||
    category.includes("library validation") ||
    category.includes("error detection") ||
    category.includes("tracking stability") ||
    category.includes("tag firing behavior")
  )
}

/** User-facing interaction bucket for the audit results table (not audit category names). */
export function deriveInteractionType(
  scenarioId?: string,
  category?: string,
  scenarioTitle?: string
): string {
  const id = String(scenarioId || "").toLowerCase()
  const cat = String(category || "").toLowerCase()
  const title = String(scenarioTitle || "").toLowerCase()
  const blob = `${id} ${cat} ${title}`

  if (FORM_SCENARIO_RE.test(blob)) return "Form"
  if (SCROLL_SCENARIO_RE.test(blob)) return "Scroll"
  if (VIDEO_SCENARIO_RE.test(blob)) return "Video"
  if (SEARCH_SCENARIO_RE.test(blob)) return "Search"
  if (/hover/i.test(blob)) return "Hover"
  if (INTERNAL_CAMPAIGN_RE.test(blob)) return "Click"
  if (CTA_SCENARIO_RE.test(blob) || cat.includes("interaction tracking")) return "Click"
  if (/click|button|link|cta/i.test(blob)) return "Click"
  if (cat.includes("form")) return "Form"

  if (isPageLoadAudit(id, cat)) return "Page Load"
  if (id.startsWith("gtm_")) return "Page Load"

  return "Page Load"
}

function parseHrefFromText(...parts: string[]): string | undefined {
  for (const p of parts) {
    const m = String(p).match(/href[=:]?\s*["']?([^"'\s,)]+)/i)
    if (m?.[1]) return m[1]
    const url = String(p).match(/https?:\/\/[^\s"')]+/i)
    if (url?.[0]) return url[0]
  }
  return undefined
}

function parseElementClass(...parts: string[]): string | undefined {
  for (const p of parts) {
    const m = String(p).match(/class="([^"]+)"/i)
    if (m?.[1]) return m[1]
  }
  return undefined
}

function parseSectionHeading(...parts: string[]): string | undefined {
  for (const p of parts) {
    const s = String(p)
    // From CTA engine button_info: [section="Grow with Confidence"]
    const m = s.match(/\[section="([^"]+)"\]/i)
    if (m?.[1]?.trim()) return m[1].trim().slice(0, 120)
    const mSec = s.match(/Section:\s*"([^"]+)"/i)
    if (mSec?.[1]?.trim()) return mSec[1].trim().slice(0, 120)
    const m2 = s.match(/section heading:\s*"?(.+?)"?\s*$/i)
    if (m2?.[1]?.trim()) return m2[1].trim().slice(0, 120)
  }
  return undefined
}

/** CTA placement zone from audit evidence (header, hero/banner, card, etc.). */
function parsePlacement(...parts: string[]): string | undefined {
  for (const p of parts) {
    const s = String(p)
    const m = s.match(/Placement:\s*"([^"]+)"/i)
    if (m?.[1]?.trim()) return m[1].trim().slice(0, 80)
    const m2 = s.match(/\[placement="([^"]+)"\]/i)
    if (m2?.[1]?.trim()) return m2[1].trim().slice(0, 80)
  }
  return undefined
}

function parseCtaLabelFromRow(row: AuditRowContext): string | undefined {
  const sources = [
    String(row.details || ""),
    String(row.ui_details || ""),
    ...(row.evidence || []).map((e) => String(e)),
  ]
  for (const src of sources) {
    const cta = src.match(/\bCTA\s+"([^"]+)"/i)
    if (cta?.[1]?.trim()) return cta[1].trim().slice(0, 120)
    const target = src.match(/Target Element:\s*<[^>]+>\s*"([^"]+)"/i)
    if (target?.[1]?.trim()) return target[1].trim().slice(0, 120)
    const target2 = src.match(/Target Element:\s*.*?"([^"]+)"/i)
    if (target2?.[1]?.trim()) return target2[1].trim().slice(0, 120)
  }
  return undefined
}

/** Metadata for Click rows: placement zone, section heading, and CTA label. */
export function buildClickMetadataSummary(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  if (meta) {
    const parts: string[] = []
    const placementId = String(meta.placement_id || "").trim()
    const section = String(meta.section_heading || "").trim()
    const label = String(meta.control_label || meta.text || "").trim()
    if (placementId) parts.push(`Placement: ${placementId}`)
    if (section) parts.push(`Section: "${section}"`)
    if (label) parts.push(`CTA: "${label}"`)
    if (parts.length) return parts.join(" | ")
  }

  const scenarioId = String(row.scenario_id || "").toLowerCase()
  const sources = [row.details || "", row.recommendation || "", ...(row.evidence || [])]

  // Aggregate summary row: list each tested CTA with placement + section heading.
  if (scenarioId === "button_click_tracking") {
    const pairs: string[] = []
    for (const s of sources) {
      const line = String(s)
      const withPlacement = line.match(
        /Placement:\s*"([^"]+)"\s*\|\s*CTA:\s*"([^"]+)"\s*\|\s*Section:\s*"([^"]+)"/i
      )
      if (withPlacement) {
        pairs.push(`${withPlacement[1]}: "${withPlacement[3]}" → "${withPlacement[2]}"`)
        continue
      }
      const pair = line.match(/CTA:\s*"([^"]+)"\s*\|\s*Section:\s*"([^"]+)"/i)
      if (pair) {
        pairs.push(`"${pair[2]}" → "${pair[1]}"`)
        continue
      }
      const placeOnly = line.match(/Placement:\s*"([^"]+)"/i)
      if (placeOnly) pairs.push(placeOnly[1])
      const secOnly = line.match(/Section:\s*"([^"]+)"/i)
      if (secOnly) pairs.push(`"${secOnly[1]}"`)
    }
    if (pairs.length) return pairs.slice(0, 4).join(" | ")
  }

  const placement = parsePlacement(...sources)
  const section = parseSectionHeading(...sources)
  const cta = parseCtaLabelFromRow(row)
  const parts: string[] = []
  if (placement) parts.push(`Placement: ${placement}`)
  if (section) parts.push(`Section: "${section}"`)
  if (cta) parts.push(`CTA: "${cta}"`)

  if (parts.length) return parts.join(" | ")

  const fallback = parseInteractionLabel(
    row.details,
    row.evidence,
    row.scenario_title,
    row.element_metadata
  )
  if (fallback && fallback !== "Issue" && !/button click tracking/i.test(fallback)) {
    return `CTA: "${fallback}"`
  }
  return "-"
}

function isInfrastructureScenarioId(scenarioId?: string): boolean {
  const sid = String(scenarioId || "").trim().toLowerCase()
  if (!sid) return false
  const infrastructureIds = new Set([
    "adobe_launch",
    "aep_alloy_launch",
    "adobe_analytics_beacons",
    "adobe_analytics_js",
    "adobe_dtm",
    "rsid_detection",
    "pagename_detection",
    "multiple_report_suite",
    "multiple_server_calls",
    "aep_config_id",
    "aep_interact_ee",
    "aep_page_view",
    "gtm_tag_presence",
    "gtm_library_validation",
    "gtm_error_detection",
    "page404_error_tagging",
    "404_tracking",
    "ga4_page_view_coverage",
    "ga4_duplicate_events",
    "ga4_business_events_presence",
    "ga4_events_without_parameters",
    "ga4_multiple_properties",
  ])
  if (infrastructureIds.has(sid)) return true
  if (sid.startsWith("ga4_")) return true
  return (
    sid.includes("pagename") ||
    sid.includes("beacon") ||
    sid.includes("rsid") ||
    sid.includes("404") ||
    sid.includes("dtm")
  )
}

/** Metadata from structured element_metadata (all interaction types). */
export function buildStructuredElementMetadata(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  if (!meta) return ""

  const parts: string[] = []
  const placementId = String(meta.placement_id || "").trim()
  const section = String(meta.section_heading || "").trim()
  const label = String(meta.control_label || meta.text || "").trim()
  const interactionKind = String(meta.interaction_kind || "").trim()

  if (placementId) parts.push(`Placement: ${placementId}`)
  if (section) parts.push(`Section: "${section}"`)
  if (label) parts.push(`Element: "${label}"`)
  if (interactionKind && !label) parts.push(`Kind: ${interactionKind.replace(/_/g, " ")}`)

  return parts.join(" | ")
}

/** Metadata for page-load / infrastructure scenarios (no DOM element context). */
export function buildInfrastructureMetadata(row: AuditRowContext, pageUrl?: string): string {
  const parts: string[] = []
  const details = String(row.details || row.ui_details || "").trim()
  if (details) parts.push(details.slice(0, 160))

  const evidence = row.evidence || []
  const beaconCount = evidence.filter(
    (item) => typeof item === "string" && !item.startsWith("__METADATA_SOURCE_URL__")
  ).length
  if (beaconCount > 0) {
    parts.push(`Evidence items: ${beaconCount}`)
  }

  const page = String(pageUrl || row.source_url || "").trim()
  if (page) {
    try {
      const u = new URL(page)
      parts.push(`Page: ${u.pathname || "/"}${u.search ? u.search : ""}`)
    } catch {
      parts.push(`Page: ${page.slice(0, 80)}`)
    }
  }

  return parts.filter(Boolean).join(" | ")
}

export function buildMetadataSummary(
  row: AuditRowContext,
  pageUrl?: string
): string {
  const structured = buildStructuredElementMetadata(row)
  if (structured) return structured

  if (isInfrastructureScenarioId(row.scenario_id)) {
    const infra = buildInfrastructureMetadata(row, pageUrl)
    if (infra) return infra
  }

  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  if (type === "Click") {
    const clickMeta = buildClickMetadataSummary(row)
    if (clickMeta && clickMeta !== "-") return clickMeta
  }

  const label = parseInteractionLabel(
    row.details,
    row.evidence,
    row.scenario_title,
    row.element_metadata
  )
  const parts: string[] = []

  if (label !== "—" && label !== "Issue") {
    parts.push(`Element: "${label}"`)
  }

  const page = String(pageUrl || row.source_url || "").trim()
  if (page) {
    try {
      const u = new URL(page)
      parts.push(`Page: ${u.pathname || "/"}${u.search ? u.search : ""}`)
    } catch {
      parts.push(`Page: ${page.slice(0, 80)}`)
    }
  }

  if (parts.length === 0) {
    const det = String(row.ui_details || row.details || "").trim()
    if (det && !/tracking calls after interaction/i.test(det)) {
      return det.slice(0, 200)
    }
    return "—"
  }

  return parts.join(" | ")
}

function toCamelCase(str: string): string {
  return String(str || "")
    .replace(/[^a-zA-Z0-9\s]/g, "")
    .split(/\s+/)
    .filter(Boolean)
    .map((w, i) =>
      i === 0 ? w.toLowerCase() : w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()
    )
    .join("")
}

export { extractGoalMetricsFromProject } from "@/lib/define-goals-contract"

/** @deprecated Use findMatchingGoalMetricForHeal from audit-heal-scenario-registry. */
export function findMatchingGoalMetric(
  metrics: GoalMetricSpec[],
  row: AuditRowContext
): GoalMetricSpec | null {
  return findMatchingGoalMetricForHeal(metrics, row)
}

/** Scenario-row to metric pairing for heal scoping (no free-text pattern tables). */
export function healRowMatchesMetric(
  metric: GoalMetricSpec,
  row: HealScenarioRow & AuditRowContext
): boolean {
  return healRowMatchesMetricSpec(metric, row)
}

function detectContextWrapper(
  metric: GoalMetricSpec,
  isGtm: boolean
): string {
  const paths = [...metric.eventPaths, ...metric.dimensions.flatMap((d) => d.datalayerPaths)]
  const counts: Record<string, number> = {}
  paths.forEach((path) => {
    if (typeof path === "string" && path.includes(".")) {
      const ctx = path.split(".")[0]?.trim()
      if (ctx) counts[ctx] = (counts[ctx] || 0) + 1
    }
  })
  if (Object.keys(counts).length > 0) {
    return Object.entries(counts).sort(([, a], [, b]) => b - a)[0][0]
  }

  const name = metric.metricName.toLowerCase()
  const dims = metric.dimensions.map((d) => d.name.toLowerCase()).join(" ")
  if (name.includes("internal campaign") || dims.includes("internal campaign")) {
    return "internalCampaign"
  }
  if (name.includes("form") || dims.includes("form")) return "form"
  if (name.includes("search") || dims.includes("search")) return "search"
  if (isGtm) return "data"
  return "data"
}

function propertyKeyForDimension(dimensionName: string, wrapper: string): string {
  const n = dimensionName.trim().toLowerCase()
  if (wrapper === "internalCampaign") {
    if (n.includes("category")) return "category"
    if (n.includes("title")) return "title"
    if (n.includes("cta") && n.includes("text")) return "ctatext"
    if (n.includes("slot")) return "slot"
  }
  if (wrapper === "form") {
    if (n === "form name") return "name"
    if (n === "form category") return "category"
  }
  if (wrapper === "search" && n.includes("keyword")) return "keyword"
  return toCamelCase(dimensionName)
}

function buildPropertiesFromMetric(
  metric: GoalMetricSpec,
  wrapper: string,
  substitutions: Record<string, string>
): Record<string, string> {
  const properties: Record<string, string> = {}

  const pathKeys: Record<string, string> = {}
  metric.dimensions.forEach((d) => {
    d.datalayerPaths.forEach((path) => {
      if (path.includes(".")) {
        const key = path.split(".")[1]
        if (key) pathKeys[key] = d.name
      }
    })
  })

  const resolveSub = (key: string): string | undefined => {
    const k = key.trim()
    if (!k) return undefined
    const snake = k.replace(/([A-Z])/g, "_$1").toLowerCase().replace(/^_/, "")
    return (
      substitutions[k] ||
      substitutions[snake] ||
      substitutions[k.toLowerCase()] ||
      substitutions[toCamelCase(k.replace(/_/g, " "))]
    )
  }

  metric.dimensions.forEach((dim) => {
    const pathKey = dim.datalayerPaths
      .map((p) => (p.includes(".") ? p.split(".")[1] : null))
      .find((k): k is string => Boolean(k))
    const key = pathKey || propertyKeyForDimension(dim.name, wrapper)
    const placeholder = `<${dim.name}>`
    properties[key] = resolveSub(key) || placeholder
  })

  if (Object.keys(properties).length === 0 && metric.eventPaths.length > 0) {
    metric.eventPaths.forEach((path) => {
      if (!path.includes(".")) return
      const key = path.split(".")[1]
      if (!key || properties[key]) return
      properties[key] = resolveSub(key) || `<${key}>`
    })
  }

  if (Object.keys(properties).length === 0) {
    const label = substitutions.link_text || substitutions.linkText || substitutions.ctatext
    if (label) {
      properties.link_text = label
      properties.link_url = substitutions.link_url || substitutions.linkUrl || "<Click URL>"
    }
  }

  return properties
}

function interactionTypeToFallbackFilterKey(interactionType: string): string | null {
  switch (interactionType) {
    case "Click":
      return "cta"
    case "Form":
      return "form"
    case "Scroll":
      return "scroll"
    case "Search":
      return "search"
    case "Hover":
      return "hover"
    case "Page Load":
      return "page_load"
    default:
      return null
  }
}

function buildDefaultTechnicalFixDataLayerObject(
  interactionType: string,
  isGtm: boolean,
  options: {
    label: string
    href: string
    scenarioId?: string
    pageUrl?: string
  }
): Record<string, unknown> {
  if (interactionType === "Video") {
    return {
      event: isGtm ? "video_start" : "videoStart",
      video: {
        title: "<Video Title>",
        percent: "<Video Percent>",
      },
    }
  }

  const filterKey = interactionTypeToFallbackFilterKey(interactionType)
  if (filterKey) {
    const fromKey = buildFallbackDataLayerFromFilterKey(filterKey, isGtm, options)
    if (fromKey) return fromKey
  }

  const pageLoad = buildFallbackDataLayerFromFilterKey("page_load", isGtm, options)
  return pageLoad || { event: isGtm ? "page_view" : "pageLoad" }
}

function buildFilterKeyFallbackTechnicalFix(
  filterKey: string,
  options: {
    isGtm: boolean
    interactionLabel: string
    scenarioId?: string
    pageUrl?: string
    details?: string
    recommendation?: string
    evidence?: string[]
  }
): { snippet: string; available: boolean } | null {
  const pushFn = options.isGtm ? "dataLayer.push" : "adobeDataLayer.push"
  const href =
    parseHrefFromText(
      options.details || "",
      options.recommendation || "",
      ...(options.evidence || [])
    ) || "<Click URL>"
  const label =
    options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"
  const dataLayerObj = buildFallbackDataLayerFromFilterKey(filterKey, options.isGtm, {
    label,
    href,
    scenarioId: options.scenarioId,
    pageUrl: options.pageUrl,
  })
  if (!dataLayerObj) return null
  const jsonString = JSON.stringify(dataLayerObj, null, 2)
  const code = `${pushFn}(${jsonString});`
  return {
    snippet: formatTechnicalFixWithDeploymentGuidance(code, options.isGtm),
    available: true,
  }
}

function buildFallbackTechnicalFixSnippet(options: {
  isGtm: boolean
  interactionType?: string
  scenarioId?: string
  interactionLabel: string
  pageUrl?: string
  details?: string
  recommendation?: string
  evidence?: string[]
}): { snippet: string; available: boolean } {
  const pushFn = options.isGtm ? "dataLayer.push" : "adobeDataLayer.push"
  const href =
    parseHrefFromText(
      options.details || "",
      options.recommendation || "",
      ...(options.evidence || [])
    ) || "<Click URL>"
  const label =
    options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"
  const dataLayerObj = buildDefaultTechnicalFixDataLayerObject(
    options.interactionType || "Page Load",
    options.isGtm,
    {
      label,
      href,
      scenarioId: options.scenarioId,
      pageUrl: options.pageUrl,
    }
  )
  const jsonString = JSON.stringify(dataLayerObj, null, 2)
  const code = `${pushFn}(${jsonString});`
  return {
    snippet: formatTechnicalFixWithDeploymentGuidance(code, options.isGtm),
    available: true,
  }
}

function normalizeDeployPlatformForGuidance(
  platformOrIsGtm: AuditDeployPlatform | boolean
): AuditDeployPlatform {
  if (typeof platformOrIsGtm === "boolean") {
    return platformOrIsGtm ? "gtm" : "adobe_launch"
  }
  return platformOrIsGtm
}

/** Format Technical Fix as numbered deployment steps with the data layer code in Step 1. */
export function formatTechnicalFixWithDeploymentGuidance(
  codeSnippet: string,
  platformOrIsGtm: AuditDeployPlatform | boolean
): string {
  const code = String(codeSnippet || "").trim()
  if (!code) return code

  const platform = normalizeDeployPlatformForGuidance(platformOrIsGtm)

  if (platform === "gtm") {
    return [
      "Step 1: Include this data layer snippet on the website (site template or GTM tag):",
      "",
      code,
      "",
      "Step 2: Publish the GTM container.",
      "",
      "Step 3: Validate the implementation in Tag Assistant or the network tab.",
    ].join("\n")
  }

  if (platform === "aep_websdk") {
    return [
      "Step 1: Add a Launch rule (or site handler) that fires this AEP Web SDK sendEvent on the interaction:",
      "",
      code,
      "",
      "Step 2: Publish the Launch library and confirm the datastream mapping in AEP Data Collection.",
      "",
      "Step 3: Validate /interact or /ee requests in Experience Platform Debugger or the network tab.",
    ].join("\n")
  }

  return [
    "Step 1: Include this data layer snippet on the website (site code or Adobe Launch rule):",
    "",
    code,
    "",
    "Step 2: Publish the Launch library / AppMeasurement build.",
    "",
    "Step 3: Validate in the debugger or network tab.",
  ].join("\n")
}

export function buildTechnicalFixSnippet(
  metric: GoalMetricSpec | null,
  options: {
    isGtm: boolean
    interactionType?: string
    scenarioId?: string
    scenarioTitle?: string
    category?: string
    interactionLabel: string
    pageUrl?: string
    details?: string
    recommendation?: string
    evidence?: string[]
  }
): { snippet: string; available: boolean } {
  const pushFn = options.isGtm ? "dataLayer.push" : "adobeDataLayer.push"

  if (!metric) {
    return buildFallbackTechnicalFixSnippet(options)
  }

  const href =
    parseHrefFromText(
      options.details || "",
      options.recommendation || "",
      ...(options.evidence || [])
    ) || "<Click URL>"

  const label =
    options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"

  const substitutions: Record<string, string> = {
    link_text: label,
    linkText: label,
    link_url: href,
    linkUrl: href,
    ctatext: label,
    ctaText: label,
    title: label,
    name: label,
    keyword: label,
  }

  const wrapper = detectContextWrapper(metric, options.isGtm)
  const properties = buildPropertiesFromMetric(metric, wrapper, substitutions)
  const dataLayerObj: Record<string, unknown> = {
    event: metric.eventName,
  }

  if (Object.keys(properties).length > 0) {
    if (wrapper === "search" && properties.keyword) {
      dataLayerObj.search = { keyword: properties.keyword }
    } else if (
      wrapper &&
      wrapper !== "data" &&
      (wrapper === "internalCampaign" || wrapper === "form" || !options.isGtm)
    ) {
      dataLayerObj[wrapper] = properties
    } else {
      Object.assign(dataLayerObj, properties)
    }
  }

  const jsonString = JSON.stringify(dataLayerObj, null, 2)
  const code = `${pushFn}(${jsonString});`
  return {
    snippet: formatTechnicalFixWithDeploymentGuidance(code, options.isGtm),
    available: true,
  }
}

/** Technical Fix is shown only for rows that need remediation (not Accurate/PASS). */
export function shouldShowTechnicalFix(rawStatus: string | undefined): boolean {
  const u = String(rawStatus || "").toUpperCase()
  return u === "FAIL" || u === "WARN" || u === "ORPHAN"
}

export function enrichAuditRow(
  row: AuditRowContext,
  pageUrl: string | undefined,
  goalMetrics: GoalMetricSpec[],
  auditType: string,
  issueTypeLabel: string
): EnrichedAuditRow {
  const derivedInteractionType = deriveInteractionType(
    row.scenario_id,
    row.category,
    row.scenario_title
  )
  const storedKey = String(row.interaction_filter_key || "").trim()
  const resolvedKey =
    storedKey ||
    resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) ||
    ""
  const interactionType = resolvedKey ? getFilterKeyLabelSync(resolvedKey) : "Unclassified"
  let interaction = parseInteractionLabel(
    row.details,
    row.evidence,
    row.scenario_title,
    row.element_metadata
  )
  if (interaction === "—" || !interaction.trim()) {
    interaction =
      String(row.scenario_title || "").trim() ||
      String(row.scenario_id || "").trim() ||
      String(row.category || "").trim() ||
      "Issue"
  }
  const metadata = buildMetadataSummary(row, pageUrl)
  let technicalFix = ""
  let technicalFixAvailable = false
  if (shouldShowTechnicalFix(row.status)) {
    const expectedContract = readExpectedContract(row)
    if (expectedContract) {
      const platform = resolveAuditDeployPlatform(auditType, expectedContract)
      technicalFix = contractToTechnicalFix(expectedContract, platform)
      technicalFixAvailable = Boolean(technicalFix.trim())
    }
  }

  return {
    interactionType,
    interaction,
    metadata,
    issueType: issueTypeLabel,
    technicalFix,
    technicalFixAvailable,
  }
}

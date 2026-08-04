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
  detected_interaction_filter_key?: string | null
  runtime_interaction_filter_key?: string | null
  final_interaction_filter_key?: string | null
  element_metadata?: Record<string, unknown> | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  prescriptive_mode?: boolean
  gap_code?: string | null
  gap_details?: unknown[] | null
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

const GA4_MISSING_PARAMS_EXPECTED =
  "This GA4 collect call is missing custom event parameters (ep.*) such as page_location, page_title, or page_referrer."

/** Fallback copy used only when no structured gap evidence is available. */
const AUDIT_DETAIL_FALLBACK_BY_SCENARIO: Record<string, string> = {
  ga4_events_without_parameters:
    "While loading this page, the GA4 call is missing required custom parameters.",
  ga4_multiple_properties:
    "While loading this page, more than one GA4 measurement ID was detected.",
  ga4_duplicate_events:
    "A duplicate GA4 call occurred while loading this page.",
  ga4_page_view_coverage:
    "While loading this page, the page_view call did not occur.",
}

/** Shape of structured gap_details rows persisted by the audit engine. */
type StructuredGapDetail =
  | string
  | {
      kind?: string
      key?: string
      name?: string
      measurement_id?: string
      event_name?: string
      parameters?: string[]
      missing_parameters?: string[]
      count?: number
      [k: string]: unknown
    }

function collectMissingParameterNames(item: StructuredGapDetail): string[] {
  if (typeof item === "string") {
    const s = item.trim()
    return s ? [s] : []
  }
  if (!item || typeof item !== "object") return []
  const names: string[] = []
  const missing = item.missing_parameters
  if (Array.isArray(missing)) {
    for (const p of missing) names.push(String(p))
  }
  const params = item.parameters
  if (Array.isArray(params)) {
    for (const p of params) names.push(String(p))
  }
  if (typeof item.key === "string") names.push(item.key)
  if (typeof item.name === "string" && item.kind !== "missing_parameters") {
    names.push(item.name)
  }
  if (typeof item.event_name === "string" && names.length === 0) {
    names.push(`${item.event_name} (no ep.* parameters)`)
  }
  return names
}

function collectMissingParamsFromObserved(
  observed: Record<string, unknown> | null | undefined
): string[] {
  if (!observed || typeof observed !== "object") return []
  const names: string[] = []
  const direct = observed.missing_parameters ?? observed.missingParameters
  if (Array.isArray(direct)) {
    for (const p of direct) names.push(String(p))
  }
  const events = observed.events
  if (Array.isArray(events)) {
    for (const ev of events) {
      if (!ev || typeof ev !== "object") continue
      const rec = ev as Record<string, unknown>
      const eventName = String(rec.event_name || rec.eventName || "").trim()
      const params = rec.missing_parameters ?? rec.missingParameters ?? rec.parameters
      if (Array.isArray(params) && params.length) {
        for (const p of params) {
          const label = eventName ? `${eventName}: ${String(p)}` : String(p)
          names.push(label)
        }
      } else if (eventName) {
        names.push(`${eventName} (no ep.* parameters)`)
      }
    }
  }
  return names
}

function asStructuredGapDetails(gapDetails: unknown): StructuredGapDetail[] {
  if (!Array.isArray(gapDetails)) return []
  return gapDetails as StructuredGapDetail[]
}

/** Render live evidence for the GA4 events-without-parameters scenario. */
function renderGa4MissingParametersDetail(
  ui: string,
  details: string,
  gapDetails: StructuredGapDetail[],
  observedContract?: Record<string, unknown> | null
): string {
  const missing = new Set<string>()
  for (const item of gapDetails) {
    for (const name of collectMissingParameterNames(item)) {
      missing.add(name)
    }
  }
  for (const name of collectMissingParamsFromObserved(observedContract)) {
    missing.add(name)
  }

  if (missing.size > 0) {
    const list = Array.from(missing).slice(0, 12)
    return `Missing GA4 custom parameters: ${list.join(", ")}`
  }

  return ""
}

/** Render live evidence for the GA4 multiple-properties scenario. */
function renderGa4MultiplePropertiesDetail(
  ui: string,
  details: string,
  gapDetails: StructuredGapDetail[]
): string {
  const ids = new Set<string>()
  for (const item of gapDetails) {
    if (typeof item === "string") {
      ids.add(item)
      continue
    }
    if (item && typeof item === "object") {
      if (typeof item.measurement_id === "string") ids.add(item.measurement_id)
      if (typeof item.name === "string") ids.add(item.name)
    }
  }

  if (ids.size > 0) {
    return `Multiple GA4 measurement IDs detected: ${Array.from(ids).join(", ")}`
  }

  return ""
}

/** Render live evidence for the GA4 duplicate-events scenario. */
function renderGa4DuplicateEventsDetail(
  ui: string,
  details: string,
  gapDetails: StructuredGapDetail[]
): string {
  const events: string[] = []
  for (const item of gapDetails) {
    if (typeof item === "string") {
      events.push(item)
      continue
    }
    if (item && typeof item === "object") {
      const name =
        (typeof item.event_name === "string" && item.event_name) ||
        (typeof item.name === "string" && item.name) ||
        ""
      if (name) {
        const count = typeof item.count === "number" ? item.count : null
        events.push(count && count > 1 ? `${name} (×${count})` : name)
      }
    }
  }

  if (events.length > 0) {
    const names = events.slice(0, 8).join(", ")
    if (/page_view/i.test(names) && events.length === 1) {
      return "A duplicate page_view call occurred while loading this page."
    }
    return `Duplicate GA4 calls occurred while loading this page: ${names}.`
  }

  return ""
}

/** Resolve the live-evidence Detail text for a scenario id. */
function renderLiveDetailForScenario(
  scenarioId: string,
  ui: string,
  details: string,
  gapDetails: unknown,
  observedContract?: Record<string, unknown> | null
): string {
  const structured = asStructuredGapDetails(gapDetails)
  const id = scenarioId.trim().toLowerCase()
  if (id === "ga4_events_without_parameters") {
    return renderGa4MissingParametersDetail(ui, details, structured, observedContract)
  }
  if (id === "ga4_multiple_properties") {
    return renderGa4MultiplePropertiesDetail(ui, details, structured)
  }
  if (id === "ga4_duplicate_events") {
    return renderGa4DuplicateEventsDetail(ui, details, structured)
  }
  return ""
}

/** Read prescriptive gap_details from top-level row or element_metadata (preserves structure). */
export function readGapDetails(
  row: AuditRowContext | Record<string, unknown>
): unknown[] {
  const record = row as Record<string, unknown>
  const top = record.gap_details
  if (Array.isArray(top) && top.length) {
    return top.filter((item) => item !== null && item !== undefined && item !== "")
  }
  const meta = record.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    const nested = (meta as Record<string, unknown>).gap_details
    if (Array.isArray(nested) && nested.length) {
      return nested.filter((item) => item !== null && item !== undefined && item !== "")
    }
  }
  return []
}

/**
 * Normalize probe labels like `<button> "Slide 2"` to plain text for UI columns.
 * Keeps human-readable copy and strips HTML tags / telemetry wrappers.
 */
export function toPlainDisplayLabel(raw: string): string {
  const input = String(raw || "").trim()
  if (!input) return ""

  // Prefer quoted text when present (CTA / Target Element format).
  const quoted = input.match(/"([^"]+)"/)
  if (quoted?.[1]?.trim()) {
    return quoted[1].trim().slice(0, 120)
  }

  const attr = input.match(
    /\[(?:aria-label|title|value|id|alt)="([^"]+)"\]/i
  )
  if (attr?.[1]?.trim()) {
    return attr[1].trim().slice(0, 120)
  }

  let plain = input
    .replace(/<[^>]+>/g, " ")
    .replace(/\[(?:section|placement)="[^"]*"\]/gi, " ")
    .replace(/pos=\([^)]*\)/gi, " ")
    .replace(/\[[^\]]*\]/g, " ")
    .replace(/\s+/g, " ")
    .trim()

  // Tag-only placeholders such as <cta>
  if (!plain && /^<[^>]+>$/.test(input)) {
    plain = input.slice(1, -1).trim()
  }

  return plain.slice(0, 120)
}

function parseCtaLabelFromScenarioTitle(scenarioTitle?: string): string | undefined {
  const match = String(scenarioTitle || "").match(
    /^(?:AEP|GTM)\s+Button\s+Click\s*-\s*(.+)$/i
  )
  if (match?.[1]?.trim()) {
    return toPlainDisplayLabel(match[1].trim()).slice(0, 120) || undefined
  }
  return undefined
}

function parseFormLabelFromScenarioTitle(scenarioTitle?: string): string | undefined {
  const match = String(scenarioTitle || "").match(
    /^AEP\s+Form\s+(?:Start|Submit|View|Abandon|Field Error)\s*-\s*"([^"]+)"/i
  )
  if (match?.[1]?.trim()) return match[1].trim().slice(0, 120)
  return undefined
}

function formatLabelWithSection(
  label: string,
  section: string,
  kind: "control" | "form" | "tab" = "control",
  placement: string = ""
): string {
  const cleanLabel = String(label || "").trim()
  const cleanSection = String(section || "").trim()
  const cleanPlacement = String(placement || "").trim()
  if (!cleanLabel && !cleanSection && !cleanPlacement) return ""
  const prefix =
    kind === "form" ? "form is" : kind === "tab" ? "tab is" : "cta is"
  const around =
    cleanSection ||
    (cleanPlacement && cleanPlacement.toLowerCase() !== cleanLabel.toLowerCase()
      ? cleanPlacement
      : "")
  if (around && cleanPlacement && cleanSection &&
      cleanPlacement.toLowerCase() !== cleanSection.toLowerCase()) {
    return `${prefix} ${cleanLabel || "Unknown"} section is ${cleanSection} placement is ${cleanPlacement}`
  }
  if (around) {
    return `${prefix} ${cleanLabel || "Unknown"} section is ${around}`
  }
  return `${prefix} ${cleanLabel}`
}

type ScopedInteractionUi = {
  action: string
  kind: string
  labelKind: "control" | "tab"
}

/** Mirrors backend _SCOPED_INTERACTION_UI for detail + metadata copy. */
const SCOPED_INTERACTION_UI: Record<string, ScopedInteractionUi> = {
  tabs: { action: "clicking the tab", kind: "tab", labelKind: "tab" },
  dropdown: { action: "clicking the dropdown menu", kind: "dropdown menu", labelKind: "control" },
  filters: { action: "clicking the filter", kind: "filter", labelKind: "control" },
  location: { action: "clicking the location control", kind: "location control", labelKind: "control" },
  mouseover: { action: "hovering over", kind: "hover target", labelKind: "control" },
  search: { action: "using the search field", kind: "search field", labelKind: "control" },
  popup: { action: "opening the pop up menu", kind: "pop up menu", labelKind: "control" },
  modal_interaction: { action: "interacting with the modal", kind: "modal", labelKind: "control" },
  alert_popup: { action: "interacting with the alert popup", kind: "alert popup", labelKind: "control" },
  tooltip: { action: "clicking the tooltip", kind: "tooltip", labelKind: "control" },
  side_drawer: { action: "opening the side drawer", kind: "side drawer", labelKind: "control" },
  fullscreen_overlay: {
    action: "opening the full-screen overlay",
    kind: "full-screen overlay",
    labelKind: "control",
  },
}

const SCOPED_PROBE_FILTER_KEYS = new Set(Object.keys(SCOPED_INTERACTION_UI))

type ScopedMetadataRule = {
  keys: string[]
  labels: string[]
  scenarioPatterns: RegExp[]
  labelKind: "control" | "form" | "tab"
}

const SCOPED_METADATA_RULES: ScopedMetadataRule[] = [
  {
    keys: ["button_click", "card_click", "text_link", "logo_home", "image_click", "click_to_top"],
    labels: [
      "Button click",
      "button_click",
      "Card click",
      "card_click",
      "Text link click",
      "text_link",
      "Logo/Home click",
      "logo_home",
      "Image click",
      "image_click",
      "Click to top",
      "click_to_top",
    ],
    scenarioPatterns: [/^(aep|gtm)_cta_/, /^cta_interaction_/, /^button_click/, /^gtm_cta_/],
    labelKind: "control",
  },
  {
    keys: ["form"],
    labels: ["Form", "form"],
    scenarioPatterns: [/^aep_form_(start|submit|view|abandon|field_error)_/, /^gtm_form_/],
    labelKind: "form",
  },
  {
    keys: ["click_phone"],
    labels: ["Click to phone", "click_phone"],
    scenarioPatterns: [/^click_to_phone_tracking/],
    labelKind: "control",
  },
  {
    keys: ["click_whatsapp"],
    labels: ["Click to WhatsApp", "click_whatsapp"],
    scenarioPatterns: [/^click_to_whatsapp_tracking/],
    labelKind: "control",
  },
  {
    keys: ["dropdown"],
    labels: ["Dropdown menus", "dropdown"],
    scenarioPatterns: [/^dropdown_menu_tracking/],
    labelKind: "control",
  },
  {
    keys: ["tabs"],
    labels: ["Tabs", "tabs"],
    scenarioPatterns: [/^tabs_tracking/],
    labelKind: "tab",
  },
  {
    keys: ["filters"],
    labels: ["Filters / Category", "filters"],
    scenarioPatterns: [/^filters_tracking/],
    labelKind: "control",
  },
  {
    keys: ["popup"],
    labels: ["Pop up interaction", "popup"],
    scenarioPatterns: [/^popup_tracking/],
    labelKind: "control",
  },
  {
    keys: ["location"],
    labels: ["Location selection", "location"],
    scenarioPatterns: [/^location_tracking/],
    labelKind: "control",
  },
  {
    keys: ["search"],
    labels: ["Search", "search"],
    scenarioPatterns: [/^internal_search_tracking/, /^search_tracking/],
    labelKind: "control",
  },
]

function resolveScopedMetadataRule(
  row: AuditRowContext,
  interactionType: string
): ScopedMetadataRule | null {
  const typeLabel = String(interactionType || "").trim()
  const filterKey = String(row.interaction_filter_key || "").trim().toLowerCase()
  const scenarioId = String(row.scenario_id || "").toLowerCase()

  for (const rule of SCOPED_METADATA_RULES) {
    if (filterKey && rule.keys.includes(filterKey)) return rule
    if (typeLabel && rule.labels.includes(typeLabel)) return rule
    if (rule.scenarioPatterns.some((pattern) => pattern.test(scenarioId))) return rule
  }
  if (filterKey && SCOPED_INTERACTION_UI[filterKey]) {
    const ui = SCOPED_INTERACTION_UI[filterKey]
    return {
      keys: [filterKey],
      labels: [],
      scenarioPatterns: [new RegExp(`^${filterKey.replace(/_/g, "_")}_tracking`)],
      labelKind: ui.labelKind,
    }
  }
  return null
}

function parseCtaLabelFromEvidence(evidence?: string[]): string | undefined {
  for (const line of evidence || []) {
    const match = String(line).match(/^CTA:\s*"([^"]+)"/i)
    if (match?.[1]?.trim()) return match[1].trim().slice(0, 120)
  }
  return undefined
}

function resolveControlMetadataLabel(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? (row.element_metadata as Record<string, unknown>)
      : {}
  const fromAction = String(meta.action_label || "").trim()
  if (fromAction) return toPlainDisplayLabel(fromAction).slice(0, 120)

  let label = String(meta.control_label || meta.text || "").trim()
  if (label.includes("|")) {
    const parts = label.split("|").map((part) => part.trim()).filter(Boolean)
    if (parts.length >= 2) {
      label = parts[0]
    }
  }
  if (label) return toPlainDisplayLabel(label).slice(0, 120)

  const fallback =
    parseCtaLabelFromEvidence(row.evidence) ||
    parseCtaLabelFromScenarioTitle(row.scenario_title) ||
    parseCtaLabelFromRow(row) ||
    parseInteractionLabel(row.details, row.evidence, row.scenario_title, row.element_metadata) ||
    ""
  return toPlainDisplayLabel(fallback).slice(0, 120)
}

function resolveFormMetadataLabel(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}
  return (
    String(meta.form_name || meta.control_label || "").trim() ||
    parseFormLabelFromScenarioTitle(row.scenario_title) ||
    ""
  )
}

function resolveMetadataSection(row: AuditRowContext, meta: Record<string, unknown>): string {
  const fromMeta = String(
    meta.section_heading ||
      meta.nearest_heading ||
      meta.card_context ||
      meta.form_heading ||
      meta.surrounding_text ||
      meta.nearby_text ||
      meta.context ||
      ""
  ).trim()
  if (fromMeta) return toPlainDisplayLabel(fromMeta).slice(0, 160)
  return (
    parseSectionHeading(
      row.details || "",
      row.recommendation || "",
      ...(row.evidence || [])
    ) || ""
  )
}

function resolveMetadataPlacement(meta: Record<string, unknown>): string {
  return formatPlacementId(String(meta.placement_id || meta.placement || "").trim())
}

/** Resolve page URL for page-view / scroll metadata (non-click interactions). */
export function resolvePageUrlForMetadata(
  row: AuditRowContext,
  pageUrl?: string
): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? (row.element_metadata as Record<string, unknown>)
      : null
  const metaHost = String(meta?.page_host || "").trim()
  const metaPath = String(meta?.page_path || "").trim()
  if (metaHost) {
    return `${metaHost}${metaPath || "/"}`
  }
  const page = String(pageUrl || row.source_url || "").trim()
  if (!page) return ""
  try {
    const u = new URL(page)
    return `${u.origin}${u.pathname || "/"}${u.search || ""}`
  } catch {
    return page.slice(0, 200)
  }
}

export function formatPageUrlMetadata(row: AuditRowContext, pageUrl?: string): string {
  const url = resolvePageUrlForMetadata(row, pageUrl)
  return url ? `page is ${url}` : "Not Applicable"
}

/** Page view + scroll (and scroll subtypes): metadata shows the page URL. */
export function isUrlMetadataInteraction(
  row: AuditRowContext,
  interactionType?: string
): boolean {
  const filterKey = resolveRowInteractionFilterKey(row).toLowerCase()
  if (filterKey === "page_load" || filterKey === "scroll" || filterKey.includes("scroll")) {
    return true
  }
  if (isScrollInteractionRow(row)) return true
  const type = String(interactionType || "").trim().toLowerCase()
  if (
    type === "page load" ||
    type === "page view" ||
    type.includes("scroll")
  ) {
    return true
  }
  const scenarioId = String(row.scenario_id || "").toLowerCase()
  return (
    scenarioId.includes("page_view") ||
    scenarioId.includes("page_load") ||
    scenarioId === "adobe_page_view" ||
    scenarioId.includes("scroll")
  )
}

/** AEP/GTM/Launch metadata: CTA/form/tab + surrounding section, or page URL for page/scroll. */
export function buildScopedInteractionMetadataSummary(
  row: AuditRowContext,
  interactionType: string,
  pageUrl?: string
): string {
  if (isUrlMetadataInteraction(row, interactionType)) {
    return formatPageUrlMetadata(row, pageUrl)
  }

  const rule = resolveScopedMetadataRule(row, interactionType)
  if (!rule) return "Not Applicable"

  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? (row.element_metadata as Record<string, unknown>)
      : {}
  const section = resolveMetadataSection(row, meta)
  const placement = resolveMetadataPlacement(meta)

  const label =
    rule.labelKind === "form"
      ? resolveFormMetadataLabel(row)
      : resolveControlMetadataLabel(row)
  if (!label || label === "—" || label === "Issue") return "Not Applicable"

  const formatted = formatLabelWithSection(
    label,
    section,
    rule.labelKind === "form" ? "form" : rule.labelKind === "tab" ? "tab" : "control",
    placement
  )
  return formatted || "Not Applicable"
}

/** @deprecated Use buildScopedInteractionMetadataSummary */
export function buildAepMetadataSummary(
  row: AuditRowContext,
  interactionType: string,
  pageUrl?: string
): string {
  return buildScopedInteractionMetadataSummary(row, interactionType, pageUrl)
}

function usesScopedInteractionMetadata(auditType: string): boolean {
  const normalized = String(auditType || "")
    .trim()
    .toLowerCase()
  return (
    normalized === "aep_websdk" ||
    normalized === "aep" ||
    normalized === "gtm" ||
    normalized === "launch" ||
    normalized === "adobe_launch" ||
    normalized === "adobe"
  )
}

const AEP_CLICK_FILTER_KEYS = new Set([
  "button_click",
  "text_link",
  "logo_home",
  "click_phone",
  "click_whatsapp",
  "click_to_top",
  "card_click",
  "image_click",
  "hero_banner",
  "popup",
  "dropdown",
  "location",
])

function parseExpectedEventFromDetailText(...sources: string[]): string {
  for (const src of sources) {
    const match = String(src).match(
      /Expected (?:GA4\/data layer )?event ['"]([^'"]+)['"]/i
    )
    if (match?.[1]?.trim()) return match[1].trim()
  }
  return ""
}

function resolveAepFormEventFromScenarioId(scenarioId?: string): string {
  const id = String(scenarioId || "").toLowerCase()
  // Order matters: more specific phase tokens before a generic form fallback.
  if (id.includes("field_error") || id.includes("fielderror") || id.includes("validation")) {
    return "web.webinteraction.formError"
  }
  if (id.includes("abandon")) {
    return "web.webinteraction.formAbandon"
  }
  if (id.includes("view") || id.includes("load")) {
    return "web.webinteraction.formView"
  }
  if (id.includes("complete")) {
    return "web.webinteraction.formComplete"
  }
  if (id.includes("submit")) {
    return "web.webinteraction.formSubmit"
  }
  return "web.webinteraction.formStart"
}

/** AEP XDM eventTypes for input-interaction filter keys (mirrors aep/plan.py heal recipes). */
const AEP_INPUT_FILTER_KEY_EVENTS: Readonly<Record<string, string>> = {
  text_input: "web.webinteraction.fieldChange",
  checkbox_selection: "web.webinteraction.fieldChange",
  radio_button_selection: "web.webinteraction.fieldChange",
  date_picker: "web.webinteraction.fieldChange",
  otp_input: "web.webinteraction.fieldChange",
  file_upload: "web.webinteraction.fileUpload",
  search: "web.webinteraction.internalSearch",
}

function resolveAepEventFromFilterKey(
  filterKey: string,
  scenarioId?: string
): string | null {
  const key = filterKey.toLowerCase()
  if (key === "form") {
    return resolveAepFormEventFromScenarioId(scenarioId)
  }
  if (key === "scroll") return "web.webinteraction.scroll"
  if (AEP_INPUT_FILTER_KEY_EVENTS[key]) {
    return AEP_INPUT_FILTER_KEY_EVENTS[key]
  }
  if (key === "hover") return "hover"
  if (key === "page_load") return "web.webpagedetails.pageViews"
  if (AEP_CLICK_FILTER_KEYS.has(key)) return "web.webinteraction.linkClicks"
  return null
}

function resolveAdobeLaunchEventLabel(filterKey: string): string | null {
  const key = String(filterKey || "").trim().toLowerCase()
  if (!key) return null
  const rawLabel = getFilterKeyLabelSync(key)
  const label =
    !rawLabel || rawLabel === "Unclassified"
      ? ""
      : rawLabel === key || rawLabel.includes("_")
        ? key.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase())
        : rawLabel
  if (!label || label === "Unclassified") return null
  return `Adobe Analytics ${label}`
}

function looksLikeAepXdmEventName(name: string): boolean {
  const n = String(name || "").trim().toLowerCase()
  if (!n) return false
  return (
    n.startsWith("web.") ||
    n.includes("webinteraction") ||
    n.includes("webpagedetails") ||
    n.includes("commerce.")
  )
}

/** Tracking Event column for AEP/GTM: expected event name (e.g. cta_click, form_start, scroll). */
export function resolveExpectedEventNameForRow(
  row: AuditRowContext,
  auditType: string
): string {
  const normalizedType = String(auditType || "").trim().toLowerCase()
  const isGtm = normalizedType === "gtm"
  const isAep = normalizedType === "aep_websdk" || normalizedType === "aep"
  const isAdobe =
    normalizedType === "launch" ||
    normalizedType === "adobe_launch" ||
    normalizedType === "adobe"

  const filterKey =
    String(row.interaction_filter_key || "").trim().toLowerCase() ||
    resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) ||
    ""

  const contractName = (() => {
    const contract = readExpectedContract(row)
    if (contract?.datalayer_event_name) {
      return String(contract.datalayer_event_name).trim()
    }
    const raw = row.expected_contract
    if (raw && typeof raw === "object" && !Array.isArray(raw)) {
      const rec = raw as Record<string, unknown>
      const direct = String(rec.datalayer_event_name || "").trim()
      if (direct) return direct
      const push = rec.expected_datalayer_push
      if (push && typeof push === "object" && !Array.isArray(push)) {
        const fromPush = String((push as Record<string, unknown>).event || "").trim()
        if (fromPush) return fromPush
      }
    }
    return ""
  })()

  // AEP click/form contracts must show XDM eventTypes — never GA4-style
  // names like internalcampaignClick from a stale blueprint / Launch goal.
  if (isAep && filterKey) {
    const aepEvent = resolveAepEventFromFilterKey(filterKey, row.scenario_id)
    if (aepEvent) {
      if (contractName && looksLikeAepXdmEventName(contractName)) {
        return contractName
      }
      return aepEvent
    }
  }

  if (isAdobe && filterKey) {
    const adobeLabel = resolveAdobeLaunchEventLabel(filterKey)
    if (adobeLabel) return adobeLabel
  }

  if (contractName) return contractName

  const gapDetailLines = (row.gap_details || []).map((item) =>
    typeof item === "string" ? item : JSON.stringify(item)
  )
  const fromDetail = parseExpectedEventFromDetailText(
    row.ui_details || "",
    row.details || "",
    ...gapDetailLines
  )
  if (fromDetail) {
    if (isAep && filterKey) {
      const aepEvent = resolveAepEventFromFilterKey(filterKey, row.scenario_id)
      if (aepEvent && !looksLikeAepXdmEventName(fromDetail)) {
        return aepEvent
      }
    }
    return fromDetail
  }

  if (isGtm && filterKey) {
    const label = parseInteractionLabel(
      row.details,
      row.evidence,
      row.scenario_title,
      row.element_metadata
    )
    const href =
      parseHrefFromText(row.details || "", ...(row.evidence || [])) ||
      "<Click URL>"
    const fallback = buildFallbackDataLayerFromFilterKey(filterKey, true, {
      label,
      href,
      scenarioId: row.scenario_id,
      pageUrl: row.source_url,
    })
    const event = fallback?.event
    if (typeof event === "string" && event.trim()) return event.trim()
  }

  const scenarioId = String(row.scenario_id || "").toLowerCase()
  if (scenarioId.includes("scroll")) {
    if (isAep) return "web.webinteraction.scroll"
    if (isAdobe) return "Adobe Analytics Scroll"
    return "scroll"
  }
  if (scenarioId.includes("form")) {
    if (isAep) {
      return resolveAepFormEventFromScenarioId(scenarioId)
    }
    if (isAdobe) return "Adobe Analytics Form"
    if (scenarioId.includes("load")) return "formLoad"
    if (scenarioId.includes("validation")) return "formValidationError"
    if (scenarioId.includes("complete")) return "formComplete"
    return scenarioId.includes("submit") ? "formSubmitted" : "formStart"
  }
  if (/(cta|button_click|click_to_phone|click_to_whatsapp|dropdown)/.test(scenarioId)) {
    if (isAep) return "web.webinteraction.linkClicks"
    if (isAdobe) return "Adobe Analytics Button click"
    return "cta_click"
  }

  return "—"
}

/** Plain-language tracking nouns for CTA detail copy by audit platform. */
function resolveCtaTrackingNouns(platformOrScenarioId?: string): {
  calls: string
  event: string
  call: string
} {
  const raw = String(platformOrScenarioId || "")
    .trim()
    .toLowerCase()
  if (
    raw === "adobe_launch" ||
    raw === "launch" ||
    raw === "adobe" ||
    raw.startsWith("cta_interaction_")
  ) {
    return {
      calls: "Adobe Analytics beacons",
      event: "Adobe Analytics event",
      call: "Adobe Analytics call",
    }
  }
  if (
    raw === "aep_websdk" ||
    raw === "aep" ||
    raw === "websdk" ||
    raw.startsWith("aep_cta_")
  ) {
    return {
      calls: "AEP Edge calls",
      event: "AEP event",
      call: "AEP call",
    }
  }
  return {
    calls: "GA4 calls",
    event: "GA4 event",
    call: "GA4 call",
  }
}

/** Rewrite legacy GA4-flavored ui_details when the audit platform is Adobe/AEP. */
function rewriteGa4DetailForPlatform(
  text: string,
  platform?: string
): string {
  const trimmed = String(text || "").trim()
  if (!trimmed || !/GA4/i.test(trimmed)) return trimmed
  const nouns = resolveCtaTrackingNouns(platform)
  if (nouns.calls === "GA4 calls") return trimmed
  return trimmed
    .replace(/no GA4 calls were observed/gi, `no ${nouns.calls} were observed`)
    .replace(/the wrong GA4 event fired/gi, `the wrong ${nouns.event} fired`)
    .replace(
      /the GA4 call is missing required fields/gi,
      `the ${nouns.call} is missing required fields`
    )
    .replace(
      /more than one GA4 call was observed/gi,
      `more than one ${nouns.call} was observed`
    )
    .replace(
      /no matching GA4 call was observed/gi,
      `no matching ${nouns.call} was observed`
    )
    .replace(/Duplicate GA4 calls/gi, `Duplicate ${nouns.calls}`)
}

/** Plain-language detail for prescriptive CTA rows saved before ui_details existed. */
function simplifyPrescriptiveCtaDetail(
  scenarioId?: string,
  details?: string,
  uiDetails?: string,
  elementMetadata?: Record<string, unknown> | null,
  scenarioTitle?: string,
  auditType?: string
): string | undefined {
  if (String(uiDetails || "").trim()) return undefined
  const id = String(scenarioId || "").toLowerCase()
  if (!/^(aep_cta_|gtm_cta_|cta_interaction_)/.test(id)) return undefined
  const det = String(details || "").trim()
  if (!/prescriptive audit/i.test(det)) return undefined

  const meta = elementMetadata || {}
  const label =
    String(meta.control_label || "").trim() ||
    parseCtaLabelFromScenarioTitle(scenarioTitle) ||
    "this button"
  const section = String(meta.section_heading || meta.nearest_heading || "").trim()
  const target = section ? `"${label}" in "${section}"` : `"${label}"`
  const nouns = resolveCtaTrackingNouns(auditType || id)

  if (/missing_tracking/i.test(det)) {
    return `While clicking ${target}, no ${nouns.calls} were observed.`
  }
  if (/wrong_event/i.test(det)) {
    return `While clicking ${target}, the wrong ${nouns.event} fired.`
  }
  if (/missing_field/i.test(det)) {
    return `While clicking ${target}, the ${nouns.call} is missing required fields.`
  }
  if (/duplicate_tracking/i.test(det)) {
    return `While clicking ${target}, more than one ${nouns.call} was observed.`
  }
  if (/no_blueprint/i.test(det)) {
    return `No tracking blueprint is configured for ${target}.`
  }
  if (/\bFAIL\b/i.test(det)) {
    return `While clicking ${target}, no ${nouns.calls} were observed.`
  }
  if (/\bWARN\b/i.test(det)) {
    return `While clicking ${target}, tracking needs a fix.`
  }
  return undefined
}

function resolveDetailControlLabel(
  details?: string,
  elementMetadata?: Record<string, unknown> | null,
  scenarioTitle?: string,
  evidence?: string[]
): string {
  const label = parseInteractionLabel(details, evidence, scenarioTitle, elementMetadata)
  if (
    label &&
    label !== "Issue" &&
    !/tracking calls after interaction/i.test(label) &&
    label.length > 2
  ) {
    return label
  }
  return "this button"
}

const SCOPED_PROBE_SCENARIO_RE =
  /^(tabs_tracking|dropdown_menu_tracking|filters_tracking|location_tracking|popup_tracking|modal_interaction_tracking|alert_popup_tracking|tooltip_tracking|side_drawer_tracking|fullscreen_overlay_tracking)/

function resolveScopedInteractionUi(
  scenarioId: string,
  elementMetadata?: Record<string, unknown> | null
): ScopedInteractionUi {
  const id = String(scenarioId || "").trim().toLowerCase()
  const filterKey = String(elementMetadata?.interaction_filter_key || "")
    .trim()
    .toLowerCase()
  if (filterKey && SCOPED_INTERACTION_UI[filterKey]) {
    return SCOPED_INTERACTION_UI[filterKey]
  }
  if (id.includes("tabs")) return SCOPED_INTERACTION_UI.tabs
  if (id.includes("dropdown")) return SCOPED_INTERACTION_UI.dropdown
  if (id.includes("filter")) return SCOPED_INTERACTION_UI.filters
  if (id.includes("popup")) return SCOPED_INTERACTION_UI.popup
  if (id.includes("location")) return SCOPED_INTERACTION_UI.location
  if (id.includes("search")) return SCOPED_INTERACTION_UI.search
  return { action: "interacting with", kind: "control", labelKind: "control" }
}

function isScopedProbeRow(
  scenarioId: string,
  details: string,
  elementMetadata?: Record<string, unknown> | null
): boolean {
  const id = String(scenarioId || "").trim().toLowerCase()
  const filterKey = String(elementMetadata?.interaction_filter_key || "")
    .trim()
    .toLowerCase()
  if (SCOPED_PROBE_SCENARIO_RE.test(id)) return true
  if (filterKey && SCOPED_PROBE_FILTER_KEYS.has(filterKey)) return true
  const label = String(elementMetadata?.control_label || elementMetadata?.text || "").trim()
  return Boolean(label && /Tracking calls after interaction:\s*\d+/i.test(String(details || "")))
}

function resolveScopedInteractionActionPhrase(
  scenarioId: string,
  elementMetadata?: Record<string, unknown> | null
): string {
  return resolveScopedInteractionUi(scenarioId, elementMetadata).action
}

function formatScopedInteractionTarget(
  label: string,
  section: string,
  scenarioId: string,
  elementMetadata?: Record<string, unknown> | null
): string {
  const cleanLabel = String(label || "").trim()
  const cleanSection = String(section || "").trim()
  const kind = resolveScopedInteractionUi(scenarioId, elementMetadata).kind

  if (cleanLabel && cleanSection) return `"${cleanLabel}" in "${cleanSection}"`
  if (cleanLabel) return `"${cleanLabel}"`
  if (cleanSection) return `the ${kind} in "${cleanSection}"`
  return `this ${kind}`
}

/** Plain-language Detail copy for GTM/Launch audit rows (when ui_details is absent). */
function renderSimpleAuditDetail(
  scenarioId: string,
  details: string,
  gapDetails: unknown[] | undefined,
  elementMetadata: Record<string, unknown> | null | undefined,
  scenarioTitle: string | undefined,
  status: string | undefined,
  evidence?: string[],
  auditType?: string
): string | undefined {
  const id = scenarioId.trim().toLowerCase()
  const st = String(status || "").toUpperCase()
  const gapText = (gapDetails || [])
    .map((g) => (typeof g === "string" ? g : JSON.stringify(g)))
    .join(" ")
  const blob = `${details} ${gapText}`.trim()
  const nouns = resolveCtaTrackingNouns(auditType || id)

  if (id === "ga4_page_view_coverage") {
    if (st === "FAIL" || /not detected|missing ga4 page_view/i.test(blob)) {
      return "While loading this page, the page_view call did not occur."
    }
    if (st === "PASS") {
      return "The page_view call fired when this page loaded."
    }
  }

  if (id === "ga4_duplicate_events") {
    if (/page_view/i.test(blob)) {
      return "A duplicate page_view call occurred while loading this page."
    }
    return "Duplicate GA4 calls occurred while loading this page."
  }

  if (SCROLL_SCENARIO_RE.test(id)) {
    if (st === "INFO") {
      return "This scroll pattern was not present on this page."
    }
    if (
      st === "FAIL" &&
      (/no scroll-depth tracking beacons were detected|no aep \/ee or \/interact|no aep interaction tracking/i.test(
        blob
      ) ||
        /no scroll tracking call occurred/i.test(blob))
    ) {
      return "No scroll tracking call (/ee or /interact) occurred while scrolling this page."
    }
    if (
      st === "WARN" ||
      /not all 25\/50\/75\/100|scroll-classified ga4 hits were seen but no 25/i.test(blob)
    ) {
      return "Scroll calls were observed, but scroll depth milestones (25%, 50%, 75%, and 100%) were not all captured."
    }
    if (st === "PASS") {
      return "Scroll depth milestones were captured while scrolling this page."
    }
  }

  if (FORM_SCENARIO_RE.test(id) || id === "form_tracking_analysis") {
    if (/returned no results|could not be performed/i.test(blob)) {
      return "Form tracking could not be tested in this automated session."
    }
    if (/no ga4 form_start|no form_start was detected/i.test(blob)) {
      return "While interacting with the form on this page, no form_start GA4 call was observed."
    }
    if (/forms detected:\s*0|no form was detected|no forms detected/i.test(blob)) {
      return "No form was detected on this page."
    }
  }

  const isClick =
    CTA_SCENARIO_RE.test(id) ||
    INTERNAL_CAMPAIGN_RE.test(id) ||
    /click_to_phone|click_to_whatsapp|image_click|logo_home|card_click|button_click|text_link|cta_tracking|scoped_interaction_/.test(
      id
    )
  const isScopedProbe =
    isScopedProbeRow(id, details, elementMetadata)

  if (isScopedProbe || isClick) {
    const label = resolveDetailControlLabel(details, elementMetadata, scenarioTitle, evidence)
    const section = String(
      elementMetadata?.section_heading || elementMetadata?.nearest_heading || ""
    ).trim()
    const action = isScopedProbe
      ? resolveScopedInteractionActionPhrase(id, elementMetadata)
      : "clicking"
    const target = isScopedProbe
      ? formatScopedInteractionTarget(label, section, id, elementMetadata)
      : label === "this button"
        ? "the button"
        : `"${label}"`

    const trackingMatch = details.match(/Tracking calls after interaction:\s*(\d+)/i)
    if (trackingMatch && st === "PASS") {
      const count = Number.parseInt(trackingMatch[1], 10)
      const callWord = count === 1 ? nouns.call : nouns.calls
      if (isScopedProbe) {
        return `While ${action} ${target}, ${count} ${callWord} were observed.`
      }
      return `While clicking ${target}, ${count} ${callWord} were observed.`
    }

    if (/Expected GA4\/data layer event/i.test(blob)) {
      if (/observed:/i.test(blob) && !/No data layer pushes or GA4 collect hits captured after interaction/i.test(blob)) {
        return isScopedProbe
          ? `While ${action} ${target}, no matching ${nouns.call} was observed for this interaction.`
          : `While clicking ${target}, no matching ${nouns.call} was observed for this interaction.`
      }
      return isScopedProbe
        ? `While ${action} ${target}, no ${nouns.calls} were observed.`
        : `While clicking ${target}, no ${nouns.calls} were observed.`
    }

    if (
      /no GA4 collect hit was detected|no tracking fired|Tracking calls after interaction:\s*0|missing_tracking|No analytics beacons or data layer pushes captured after interaction|No s\.tl\(\) link tracking/i.test(
        blob
      )
    ) {
      return isScopedProbe
        ? `While ${action} ${target}, no ${nouns.calls} were observed.`
        : `While clicking ${target}, no ${nouns.calls} were observed.`
    }

    if (/wrong tracking event|wrong_event|unexpected ga4 event/i.test(blob)) {
      return isScopedProbe
        ? `While ${action} ${target}, the wrong ${nouns.event} fired.`
        : `While clicking ${target}, the wrong ${nouns.event} fired.`
    }

    if (/more than one tracking|duplicate_tracking|multiple matching ga4/i.test(blob)) {
      return isScopedProbe
        ? `While ${action} ${target}, more than one ${nouns.call} was observed.`
        : `While clicking ${target}, more than one ${nouns.call} was observed.`
    }

    const ctaMatch = details.match(/\bCTA\s+"([^"]+)"/i)
    if (ctaMatch?.[1]?.trim()) {
      return isScopedProbe
        ? `While ${action} "${ctaMatch[1].trim()}", no ${nouns.calls} were observed.`
        : `While clicking "${ctaMatch[1].trim()}", no ${nouns.calls} were observed.`
    }
  }

  return undefined
}

/** Detail text shown in the audit results table (prefers live evidence, then ui_details). */
export function getAuditDetailDisplay(
  scenarioId?: string,
  uiDetails?: string,
  details?: string,
  gapDetailsOrMetadata?: unknown[] | Record<string, unknown> | null,
  observedOrTitle?: Record<string, unknown> | string | null,
  observedContract?: Record<string, unknown> | null,
  status?: string,
  evidence?: string[],
  auditType?: string
): string {
  const gapDetails = Array.isArray(gapDetailsOrMetadata) ? gapDetailsOrMetadata : undefined
  const elementMetadata = Array.isArray(gapDetailsOrMetadata)
    ? null
    : (gapDetailsOrMetadata as Record<string, unknown> | null | undefined)
  const scenarioTitle =
    typeof observedOrTitle === "string" ? observedOrTitle : undefined
  const observed =
    observedContract ??
    (observedOrTitle &&
    typeof observedOrTitle === "object" &&
    !Array.isArray(observedOrTitle)
      ? (observedOrTitle as Record<string, unknown>)
      : null)

  const id = String(scenarioId || "").trim().toLowerCase()
  const platformHint = auditType || id
  const ui = rewriteGa4DetailForPlatform(String(uiDetails || "").trim(), platformHint)
  const det = String(details || "").trim()

  const live = renderLiveDetailForScenario(id, ui, det, gapDetails, observed)
  if (live) return live

  if (ui) return ui

  const simplified = simplifyPrescriptiveCtaDetail(
    scenarioId,
    details,
    uiDetails,
    elementMetadata,
    scenarioTitle,
    auditType
  )
  if (simplified) return simplified

  const plain = renderSimpleAuditDetail(
    id,
    det,
    gapDetails,
    elementMetadata,
    scenarioTitle,
    status,
    evidence,
    auditType
  )
  if (plain) return plain

  const fallback = AUDIT_DETAIL_FALLBACK_BY_SCENARIO[id]
  if (fallback) return fallback

  const gapJoined = (gapDetails || [])
    .map((g) => {
      if (typeof g === "string") return g.trim()
      if (g && typeof g === "object") return JSON.stringify(g)
      return String(g).trim()
    })
    .filter(Boolean)
    .join("\n")
  if (gapJoined) return gapJoined

  if (det) return det
  return "—"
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
  gapDetails?: unknown[],
  observedContract?: Record<string, unknown> | null,
  elementMetadata?: Record<string, unknown> | null,
  scenarioTitle?: string,
  evidence?: string[],
  auditType?: string
): string {
  const current = getAuditDetailDisplay(
    scenarioId,
    uiDetails,
    details,
    gapDetails ?? elementMetadata ?? undefined,
    gapDetails ? observedContract : scenarioTitle ?? observedContract,
    gapDetails ? undefined : observedContract,
    status,
    evidence,
    auditType
  )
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
  const resolve = (): string => {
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

  const resolved = resolve()
  return toPlainDisplayLabel(resolved) || resolved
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

function formatPlacementId(raw: string): string {
  const id = String(raw || "").trim()
  if (!id) return ""
  if (id.includes("_")) return id
  return id.charAt(0).toUpperCase() + id.slice(1).toLowerCase()
}

function readClickMetadataFromElementMeta(
  meta: Record<string, unknown> | null | undefined
): { section?: string; cta?: string; placement?: string } {
  if (!meta || typeof meta !== "object") return {}
  const section = String(meta.section_heading || meta.nearest_heading || "").trim()
  const cta = String(meta.control_label || "").trim()
  const placement = formatPlacementId(String(meta.placement_id || ""))
  return {
    section: section || undefined,
    cta: cta || undefined,
    placement: placement || undefined,
  }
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
  const fromTitle = parseCtaLabelFromScenarioTitle(row.scenario_title)
  if (fromTitle) return fromTitle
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

/** Adobe Launch Metadata column: button / form / search / dropdown interactions. */
const LAUNCH_METADATA_FILTER_KEYS = new Set([
  "button_click",
  "card_click",
  "text_link",
  "logo_home",
  "image_click",
  "click_to_top",
  "dropdown",
  "tabs",
  "filters",
  "popup",
  "location",
  "search",
  "form",
])

function isScrollInteractionRow(row: AuditRowContext): boolean {
  const filterKey = String(row.interaction_filter_key || "").trim().toLowerCase()
  const scenarioId = String(row.scenario_id || "").toLowerCase()
  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  return type === "Scroll" || filterKey === "scroll" || scenarioId.includes("scroll")
}

/** Whether Adobe Launch should show Metadata (tag/control context) for this row. */
function isLaunchTagMetadataAllowed(row: AuditRowContext): boolean {
  if (isScrollInteractionRow(row)) return false

  const filterKey = String(row.interaction_filter_key || "").trim().toLowerCase()
  if (filterKey) return LAUNCH_METADATA_FILTER_KEYS.has(filterKey)

  const scenarioId = String(row.scenario_id || "").toLowerCase()
  if (
    scenarioId.includes("dropdown") ||
    scenarioId.includes("tabs") ||
    scenarioId.includes("search") ||
    scenarioId.includes("form") ||
    scenarioId === "button_click_tracking" ||
    scenarioId.startsWith("cta_interaction_") ||
    /^button_click/.test(scenarioId)
  ) {
    return true
  }

  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  return type === "Click" || type === "Search" || type === "Form"
}

/** Metadata for Click rows: placement zone, section heading, and CTA label. */
export function buildClickMetadataSummary(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  if (meta) {
    const parts: string[] = []
    const placement = formatPlacementId(String(meta.placement_id || ""))
    const section = String(meta.section_heading || "").trim()
    const label = toPlainDisplayLabel(
      String(meta.control_label || meta.text || "").trim()
    )
    if (placement) parts.push(`Placement: ${placement}`)
    if (section) parts.push(`Section: "${section}"`)
    if (label) parts.push(`CTA: "${label}"`)
    if (parts.length) return parts.join(" | ")
  }

  const sources = [row.details || "", row.recommendation || "", ...(row.evidence || [])]

  // Single tag context only (do not aggregate every CTA into Metadata).
  const metaFields = readClickMetadataFromElementMeta(row.element_metadata)
  const placement = parsePlacement(...sources) || metaFields.placement
  const section = parseSectionHeading(...sources) || metaFields.section
  const cta =
    parseCtaLabelFromRow(row) ||
    parseCtaLabelFromEvidence(row.evidence) ||
    metaFields.cta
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
    "adobe_page_view",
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

/** True when the stored label is the audit engine's fallback string (e.g. "hover_animation #1"). */
function isInteractionFallbackLabel(value: string): boolean {
  const v = String(value || "").trim()
  if (!v) return true
  if (/^[a-z][a-z0-9_]*\s*#\d+$/i.test(v)) return true
  if (/^(click|hover|scroll|form|search|video|cta|button|link)_?[a-z_]*$/i.test(v)) {
    return !/\s/.test(v)
  }
  return false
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
  const rawLabel = String(meta.control_label || meta.text || "").trim()
  const selector = String(meta.selector || "").trim()
  const interactionKind = String(meta.interaction_kind || "").trim()

  if (placementId) parts.push(`Placement: ${placementId}`)
  if (section) parts.push(`Section: "${section}"`)

  if (rawLabel && !isInteractionFallbackLabel(rawLabel)) {
    parts.push(`Element: "${rawLabel}"`)
  } else if (selector) {
    parts.push(`Selector: ${selector}`)
  } else if (rawLabel) {
    parts.push(`Element: ${rawLabel} (fallback label)`)
  }

  if (interactionKind && !rawLabel && !selector) {
    parts.push(`Kind: ${interactionKind.replace(/_/g, " ")}`)
  }

  return parts.join(" | ")
}

/** True when an evidence entry looks like a structured object (not a legacy string). */
function isStructuredEvidence(item: unknown): boolean {
  return item !== null && typeof item === "object" && !Array.isArray(item)
}

/** Count evidence items, excluding source_url markers (structured or legacy string). */
function countBeaconEvidence(evidence: unknown[]): number {
  let count = 0
  for (const item of evidence) {
    if (typeof item === "string") {
      if (item.startsWith("__METADATA_SOURCE_URL__")) continue
      count++
      continue
    }
    if (isStructuredEvidence(item)) {
      const kind = (item as Record<string, unknown>).kind
      if (kind === "source_url") continue
      count++
    }
  }
  return count
}

/** Strip legacy `[host/path]` prefix baked into backend details strings. */
function stripBracketedPageLabel(details: string): string {
  return String(details || "")
    .replace(/^\[[^\]]+\]\s*/, "")
    .trim()
}

/** Metadata for page-load / infrastructure scenarios (no DOM element context). */
export function buildInfrastructureMetadata(row: AuditRowContext, pageUrl?: string): string {
  const parts: string[] = []
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null

  const details = stripBracketedPageLabel(
    String(row.details || row.ui_details || "").trim()
  )
  if (details) parts.push(details.slice(0, 160))

  const evidence = row.evidence || []
  const beaconCount = countBeaconEvidence(evidence)
  if (beaconCount > 0) {
    parts.push(`Evidence items: ${beaconCount}`)
  }

  const metaHost = String(meta?.page_host || "").trim()
  const metaPath = String(meta?.page_path || "").trim()
  if (metaHost) {
    parts.push(`Host: ${metaHost}`)
    parts.push(`Page: ${metaPath || "/"}`)
  } else {
    const page = String(pageUrl || row.source_url || "").trim()
    if (page) {
      try {
        const u = new URL(page)
        if (u.host) parts.push(`Host: ${u.host}`)
        parts.push(`Page: ${u.pathname || "/"}${u.search ? u.search : ""}`)
      } catch {
        parts.push(`Page: ${page.slice(0, 80)}`)
      }
    }
  }

  return parts.filter(Boolean).join(" | ")
}

export function buildMetadataSummary(
  row: AuditRowContext,
  pageUrl?: string
): string {
  // Page view / scroll: show the page URL instead of control metadata.
  if (isUrlMetadataInteraction(row)) {
    return formatPageUrlMetadata(row, pageUrl)
  }

  // Adobe Launch Metadata: button / form / search / dropdown tag context only.
  if (!isLaunchTagMetadataAllowed(row)) {
    return "Not Applicable"
  }

  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  const filterKey = String(row.interaction_filter_key || "").trim().toLowerCase()
  const scenarioId = String(row.scenario_id || "").toLowerCase()

  if (type === "Form" || filterKey === "form" || scenarioId.includes("form")) {
    const meta =
      row.element_metadata && typeof row.element_metadata === "object"
        ? (row.element_metadata as Record<string, unknown>)
        : {}
    const label = toPlainDisplayLabel(resolveFormMetadataLabel(row))
    const section = resolveMetadataSection(row, meta)
    if (label) {
      return formatLabelWithSection(label, section, "form") || "Not Applicable"
    }
    const structuredForm = buildStructuredElementMetadata(row)
    return structuredForm || "Not Applicable"
  }

  if (type === "Search" || filterKey === "search" || scenarioId.includes("search")) {
    const label = toPlainDisplayLabel(
      parseInteractionLabel(
        row.details,
        row.evidence,
        row.scenario_title,
        row.element_metadata
      )
    )
    if (label && label !== "Issue" && !/^internal search$/i.test(label) && !/search/i.test(label)) {
      return `Search: "${label}"`
    }
    const section = parseSectionHeading(
      row.details || "",
      row.recommendation || "",
      ...(row.evidence || [])
    )
    if (section) return `Section: "${section}"`
    const structuredSearch = buildStructuredElementMetadata(row)
    return structuredSearch || "Not Applicable"
  }

  if (filterKey === "dropdown" || scenarioId.includes("dropdown")) {
    const clickMeta = buildClickMetadataSummary(row)
    if (clickMeta && clickMeta !== "-") return clickMeta
    const structuredDropdown = buildStructuredElementMetadata(row)
    return structuredDropdown || "Not Applicable"
  }

  if (filterKey === "tabs" || scenarioId.includes("tabs")) {
    const meta =
      row.element_metadata && typeof row.element_metadata === "object"
        ? (row.element_metadata as Record<string, unknown>)
        : {}
    const label = toPlainDisplayLabel(resolveControlMetadataLabel(row))
    const section = resolveMetadataSection(row, meta)
    if (label) {
      return formatLabelWithSection(label, section, "tab") || "Not Applicable"
    }
    const structuredTabs = buildStructuredElementMetadata(row)
    return structuredTabs || "Not Applicable"
  }

  if (
    filterKey === "filters" ||
    filterKey === "popup" ||
    filterKey === "location" ||
    SCOPED_PROBE_FILTER_KEYS.has(filterKey)
  ) {
    const scoped = buildScopedInteractionMetadataSummary(row, type)
    if (scoped && scoped !== "Not Applicable") return scoped
  }

  // Button / click: prefer CTA tag metadata (placement / section / label).
  const clickMeta = buildClickMetadataSummary(row)
  if (clickMeta && clickMeta !== "-") return clickMeta

  const structured = buildStructuredElementMetadata(row)
  if (structured) return structured

  if (isInfrastructureScenarioId(row.scenario_id)) {
    return "Not Applicable"
  }

  return "Not Applicable"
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
      return "button_click"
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

export function resolveRowInteractionFilterKey(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? (row.element_metadata as Record<string, unknown>)
      : null
  const finalKey = String(
    row.final_interaction_filter_key ||
      row.runtime_interaction_filter_key ||
      meta?.final_interaction_filter_key ||
      meta?.runtime_interaction_filter_key ||
      ""
  ).trim()
  if (finalKey) return finalKey
  const storedKey = String(row.interaction_filter_key || "").trim()
  if (storedKey) return storedKey
  return (
    resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) || ""
  ).trim()
}

/** Single source of truth for resolving the Interaction Type label for a row. */
export function resolveInteractionTypeForRow(row: AuditRowContext): string {
  const resolvedKey = resolveRowInteractionFilterKey(row)
  return resolvedKey ? getFilterKeyLabelSync(resolvedKey) : "Unclassified"
}

function appendRuntimeClassificationNote(
  metadata: string,
  row: AuditRowContext,
  finalFilterKey: string
): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? (row.element_metadata as Record<string, unknown>)
      : null
  const detectedKey = String(
    row.detected_interaction_filter_key || meta?.detected_interaction_filter_key || ""
  ).trim()
  const source = String(meta?.classification_source || "").trim().toLowerCase()
  if (!finalFilterKey || !detectedKey || finalFilterKey === detectedKey) return metadata
  if (source !== "runtime_beacon_override") return metadata
  const finalLabel = getFilterKeyLabelSync(finalFilterKey) || finalFilterKey
  const detectedLabel = getFilterKeyLabelSync(detectedKey) || detectedKey
  const note = `Runtime classification: ${finalLabel} (detected as ${detectedLabel})`
  if (!metadata || metadata === "Not Applicable") return note
  return `${metadata} | ${note}`
}

export function enrichAuditRow(
  row: AuditRowContext,
  pageUrl: string | undefined,
  goalMetrics: GoalMetricSpec[],
  auditType: string,
  issueTypeLabel: string
): EnrichedAuditRow {
  const filterKey = resolveRowInteractionFilterKey(row)
  const interactionType = filterKey ? getFilterKeyLabelSync(filterKey) : "Unclassified"
  let interaction: string
  if (usesScopedInteractionMetadata(auditType)) {
    interaction = resolveExpectedEventNameForRow(row, auditType)
  } else {
    interaction = parseInteractionLabel(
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
  }
  const metadata = usesScopedInteractionMetadata(auditType)
    ? buildScopedInteractionMetadataSummary(row, interactionType, pageUrl)
    : buildMetadataSummary(row, pageUrl)
  const metadataWithClassification = appendRuntimeClassificationNote(
    metadata,
    row,
    filterKey
  )
  let technicalFix = ""
  let technicalFixAvailable = false
  if (shouldShowTechnicalFix(row.status)) {
    const expectedContract = readExpectedContract(row)
    if (expectedContract) {
      const platform = resolveAuditDeployPlatform(auditType, expectedContract)
      technicalFix = contractToTechnicalFix(expectedContract, platform)
      technicalFixAvailable = Boolean(technicalFix.trim())
    } else if (filterKey) {
      // Include page_load / scroll — Technical Fix applies to all interactions.
      const platform = resolveAuditDeployPlatform(auditType)
      const fallback = buildFilterKeyFallbackTechnicalFix(filterKey, {
        isGtm: platform === "gtm",
        interactionLabel: interaction,
        scenarioId: row.scenario_id,
        pageUrl,
        details: row.details,
        recommendation: row.recommendation,
        evidence: row.evidence,
      })
      if (fallback?.available) {
        technicalFix = fallback.snippet
        technicalFixAvailable = true
      }
    }
  }

  return {
    interactionType,
    interaction,
    metadata: metadataWithClassification,
    issueType: issueTypeLabel,
    technicalFix,
    technicalFixAvailable,
  }
}

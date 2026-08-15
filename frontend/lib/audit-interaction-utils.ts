/**
 * Derives interaction columns and Technical Fix snippets for audit result rows (all sites).
 * Technical Fix is built from Define Goals metrics/dimensions when a project is linked.
 */

import { absentIfBlank, asString, fallbackText, firstString } from "@/lib/as-string"
import {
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

function pushStringArray(target: string[], value: unknown): void {
  if (!Array.isArray(value)) return
  for (const p of value) target.push(asString(p))
}

function missingParamNamesFromGapObject(
  item: Extract<StructuredGapDetail, object>
): string[] {
  const names: string[] = []
  pushStringArray(names, item.missing_parameters)
  pushStringArray(names, item.parameters)
  if (typeof item.key === "string") names.push(item.key)
  if (typeof item.name === "string" && item.kind !== "missing_parameters") {
    names.push(item.name)
  }
  if (names.length > 0) return names
  if (typeof item.event_name === "string") {
    return [`${item.event_name} (no ep.* parameters)`]
  }
  return names
}

function collectMissingParameterNames(item: StructuredGapDetail): string[] {
  if (typeof item === "string") {
    const s = item.trim()
    return s ? [s] : []
  }
  if (!item || typeof item !== "object") return []
  return missingParamNamesFromGapObject(item)
}

function collectMissingParamsFromObserved(
  observed: Record<string, unknown> | null | undefined
): string[] {
  if (!observed || typeof observed !== "object") return []
  const names: string[] = []
  const direct = observed.missing_parameters ?? observed.missingParameters
  if (Array.isArray(direct)) {
    for (const p of direct) names.push(asString(p))
  }
  const events = observed.events
  if (!Array.isArray(events)) return names
  for (const ev of events) {
    names.push(...missingParamLabelsFromEvent(ev))
  }
  return names
}

function missingParamLabelsFromEvent(ev: unknown): string[] {
  if (!ev || typeof ev !== "object") return []
  const rec = ev as Record<string, unknown>
  const eventName = firstString(rec.event_name, rec.eventName)
  const params = rec.missing_parameters ?? rec.missingParameters ?? rec.parameters
  if (Array.isArray(params) && params.length) {
    return params.map((p) => (eventName ? `${eventName}: ${asString(p)}` : asString(p)))
  }
  if (eventName) return [`${eventName} (no ep.* parameters)`]
  return []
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
  const events = collectDuplicateEventLabels(gapDetails)
  if (events.length === 0) return ""

  const names = events.slice(0, 8).join(", ")
  if (/page_view/i.test(names) && events.length === 1) {
    return "A duplicate page_view call occurred while loading this page."
  }
  return `Duplicate GA4 calls occurred while loading this page: ${names}.`
}

function duplicateEventLabelFromItem(item: StructuredGapDetail): string | null {
  if (typeof item === "string") return item
  if (!item || typeof item !== "object") return null
  const name =
    (typeof item.event_name === "string" && item.event_name) ||
    (typeof item.name === "string" && item.name) ||
    ""
  if (!name) return null
  const count = typeof item.count === "number" ? item.count : null
  if (count && count > 1) return `${name} (×${count})`
  return name
}

function collectDuplicateEventLabels(gapDetails: StructuredGapDetail[]): string[] {
  const events: string[] = []
  for (const item of gapDetails) {
    const label = duplicateEventLabelFromItem(item)
    if (label) events.push(label)
  }
  return events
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
  const input = asString(raw)
  if (!input) return ""

  // Prefer quoted text when present (CTA / Target Element format).
  const quoted = /"([^"]{1,200})"/.exec(input)
  if (quoted?.[1]?.trim()) {
    return quoted[1].trim().slice(0, 120)
  }

  const attr = /\[(?:aria-label|title|value|id|alt)="([^"]{1,200})"\]/i.exec(
    input
  )
  if (attr?.[1]?.trim()) {
    return attr[1].trim().slice(0, 120)
  }

  let plain = input
    .replace(/<[^>]{1,200}>/g, " ")
    .replace(/\[(?:section|placement)="[^"]{0,200}"\]/gi, " ")
    .replace(/pos=\([^)]{0,80}\)/gi, " ")
    .replace(/\[[^\]]{0,200}\]/g, " ")
    .replace(/\s{1,100}/g, " ")
    .trim()

  // Tag-only placeholders such as <cta>
  if (!plain && /^<[^>]{1,200}>$/.test(input)) {
    plain = input.slice(1, -1).trim()
  }

  return plain.slice(0, 120)
}

function parseCtaLabelFromScenarioTitle(scenarioTitle?: string): string | undefined {
  const match = /^(?:AEP|GTM)\s{1,10}Button\s{1,10}Click\s{0,10}-\s{0,10}(.{1,200})$/i.exec(
    asString(scenarioTitle)
  )
  if (match?.[1]?.trim()) {
    return absentIfBlank(toPlainDisplayLabel(match[1].trim()).slice(0, 120))
  }
  return undefined
}

function parseFormLabelFromScenarioTitle(scenarioTitle?: string): string | undefined {
  const match =
    /^AEP\s{1,10}Form\s{1,10}(?:Start|Submit|View|Abandon|Field Error)\s{0,10}-\s{0,10}"([^"]{1,120})"/i.exec(
      asString(scenarioTitle)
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
  const cleanLabel = asString(label)
  const cleanSection = asString(section)
  const cleanPlacement = asString(placement)
  if (!cleanLabel && !cleanSection && !cleanPlacement) return ""
  let prefix = "cta is"
  if (kind === "form") prefix = "form is"
  else if (kind === "tab") prefix = "tab is"
  const around = cleanSection
    ? cleanSection
    : cleanPlacement && cleanPlacement.toLowerCase() !== cleanLabel.toLowerCase()
      ? cleanPlacement
      : ""
  if (around && cleanPlacement && cleanSection &&
      cleanPlacement.toLowerCase() !== cleanSection.toLowerCase()) {
    return `${prefix} ${cleanLabel ?? "Unknown"} section is ${cleanSection} placement is ${cleanPlacement}`
  }
  if (around) {
    return `${prefix} ${cleanLabel ?? "Unknown"} section is ${around}`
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
  const typeLabel = asString(interactionType)
  const filterKey = asString(row.interaction_filter_key).toLowerCase()
  const scenarioId = asString(row.scenario_id).toLowerCase()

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
  for (const line of evidence ?? []) {
    const match = /^CTA:\s{0,10}"([^"]{1,120})"/i.exec(asString(line))
    if (match?.[1]?.trim()) return match[1].trim().slice(0, 120)
  }
  return undefined
}

function resolveControlMetadataLabel(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}
  const fromAction = asString(meta.action_label)
  if (fromAction) return toPlainDisplayLabel(fromAction).slice(0, 120)

  let label = firstString(meta.control_label, meta.text)
  if (label.includes("|")) {
    const parts = label.split("|").map((part) => part.trim()).filter(Boolean)
    if (parts.length >= 2) {
      label = parts[0]
    }
  }
  if (label) return toPlainDisplayLabel(label).slice(0, 120)

  const fallback =
    parseCtaLabelFromEvidence(row.evidence) ??
    parseCtaLabelFromScenarioTitle(row.scenario_title) ??
    parseCtaLabelFromRow(row) ??
    parseInteractionLabel(row.details, row.evidence, row.scenario_title, row.element_metadata) ??
    ""
  return toPlainDisplayLabel(fallback).slice(0, 120)
}

function resolveFormMetadataLabel(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}
  const fromMeta = firstString(meta.form_name, meta.control_label)
  return fromMeta
    ? fromMeta
    : parseFormLabelFromScenarioTitle(row.scenario_title) ?? ""
}

function resolveMetadataSection(row: AuditRowContext, meta: Record<string, unknown>): string {
  const fromMeta = firstString(meta.section_heading, meta.nearest_heading, meta.card_context, meta.form_heading, meta.surrounding_text, meta.nearby_text, meta.context)
  if (fromMeta) return toPlainDisplayLabel(fromMeta).slice(0, 160)
  return (
    parseSectionHeading(
      row.details ?? "",
      row.recommendation ?? "",
      ...(row.evidence ?? [])
    ) ?? ""
  )
}

function resolveMetadataPlacement(meta: Record<string, unknown>): string {
  return formatPlacementId(firstString(meta.placement_id, meta.placement))
}

/** Resolve page URL for page-view / scroll metadata (non-click interactions). */
export function resolvePageUrlForMetadata(
  row: AuditRowContext,
  pageUrl?: string
): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  const metaHost = asString(meta?.page_host)
  const metaPath = asString(meta?.page_path)
  if (metaHost) {
    return `${metaHost}${metaPath ?? "/"}`
  }
  const page = firstString(pageUrl, row.source_url)
  if (!page) return ""
  try {
    const u = new URL(page)
    return `${u.origin}${u.pathname ?? "/"}${u.search ?? ""}`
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
  const type = asString(interactionType).toLowerCase()
  if (
    type === "page load" ||
    type === "page view" ||
    type.includes("scroll")
  ) {
    return true
  }
  const scenarioId = asString(row.scenario_id).toLowerCase()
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
      ? row.element_metadata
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
    (() => {
      if (rule.labelKind === "form") return "form"
      if (rule.labelKind === "tab") return "tab"
      return "control"
    })(),
    placement
  )
  return formatted ?? "Not Applicable"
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
  const normalized = asString(auditType)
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
    const match = /Expected (?:GA4\/data layer )?event ['"]([^'"]{1,200})['"]/i.exec(
      asString(src)
    )
    if (match?.[1]?.trim()) return match[1].trim()
  }
  return ""
}

function resolveAepFormEventFromScenarioId(scenarioId?: string): string {
  const id = asString(scenarioId).toLowerCase()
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
  const key = asString(filterKey).toLowerCase()
  if (!key) return null
  const rawLabel = getFilterKeyLabelSync(key)
  let label = ""
  if (rawLabel && rawLabel !== "Unclassified") {
    if (rawLabel === key || rawLabel.includes("_")) {
      label = key.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase())
    } else {
      label = rawLabel
    }
  }
  if (!label || label === "Unclassified") return null
  return `Adobe Analytics ${label}`
}

function looksLikeAepXdmEventName(name: string): boolean {
  const n = asString(name).toLowerCase()
  if (!n) return false
  return (
    n.startsWith("web.") ||
    n.includes("webinteraction") ||
    n.includes("webpagedetails") ||
    n.includes("commerce.")
  )
}

function readContractEventName(row: AuditRowContext): string {
  const contract = readExpectedContract(row)
  if (contract?.datalayer_event_name) {
    return asString(contract.datalayer_event_name)
  }
  const raw = row.expected_contract
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return ""
  const rec = raw
  const direct = asString(rec.datalayer_event_name)
  if (direct) return direct
  const push = rec.expected_datalayer_push
  if (push && typeof push === "object" && !Array.isArray(push)) {
    const fromPush = asString((push as Record<string, unknown>).event)
    if (fromPush) return fromPush
  }
  return ""
}

function resolveScrollEventFromScenarioId(isAep: boolean, isAdobe: boolean): string {
  if (isAep) return "web.webinteraction.scroll"
  if (isAdobe) return "Adobe Analytics Scroll"
  return "scroll"
}

function resolveGtmFormEventFromScenarioId(scenarioId: string): string {
  if (scenarioId.includes("load")) return "formLoad"
  if (scenarioId.includes("validation")) return "formValidationError"
  if (scenarioId.includes("complete")) return "formComplete"
  if (scenarioId.includes("submit")) return "formSubmitted"
  return "formStart"
}

function resolveFormEventFromScenarioId(
  scenarioId: string,
  isAep: boolean,
  isAdobe: boolean
): string {
  if (isAep) return resolveAepFormEventFromScenarioId(scenarioId)
  if (isAdobe) return "Adobe Analytics Form"
  return resolveGtmFormEventFromScenarioId(scenarioId)
}

function resolveClickEventFromScenarioId(isAep: boolean, isAdobe: boolean): string {
  if (isAep) return "web.webinteraction.linkClicks"
  if (isAdobe) return "Adobe Analytics Button click"
  return "cta_click"
}

function resolveEventFromScenarioId(
  scenarioId: string,
  isAep: boolean,
  isAdobe: boolean
): string | null {
  if (scenarioId.includes("scroll")) {
    return resolveScrollEventFromScenarioId(isAep, isAdobe)
  }
  if (scenarioId.includes("form")) {
    return resolveFormEventFromScenarioId(scenarioId, isAep, isAdobe)
  }
  if (/(cta|button_click|click_to_phone|click_to_whatsapp|dropdown)/.test(scenarioId)) {
    return resolveClickEventFromScenarioId(isAep, isAdobe)
  }
  return null
}

function resolveGtmFilterKeyEvent(row: AuditRowContext, filterKey: string): string {
  const label = parseInteractionLabel(
    row.details,
    row.evidence,
    row.scenario_title,
    row.element_metadata
  )
  const href =
    parseHrefFromText(row.details ?? "", ...(row.evidence ?? [])) ??
    "<Click URL>"
  const fallback = buildFallbackDataLayerFromFilterKey(filterKey, true, {
    label,
    href,
    scenarioId: row.scenario_id,
    pageUrl: row.source_url,
  })
  const event = fallback?.event
  return typeof event === "string" && event.trim() ? event.trim() : ""
}

type AuditPlatformFlags = {
  isGtm: boolean
  isAep: boolean
  isAdobe: boolean
}

function auditPlatformFlags(auditType: string): AuditPlatformFlags {
  const normalizedType = asString(auditType).toLowerCase()
  return {
    isGtm: normalizedType === "gtm",
    isAep: normalizedType === "aep_websdk" || normalizedType === "aep",
    isAdobe:
      normalizedType === "launch" ||
      normalizedType === "adobe_launch" ||
      normalizedType === "adobe",
  }
}

function resolveRowFilterKey(row: AuditRowContext): string {
  return (
    asString(row.interaction_filter_key).toLowerCase() ||
    (resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) ?? "")
  )
}

/** Prefer XDM contract names; otherwise the AEP filter-key eventType. */
function resolveAepPreferredEvent(
  filterKey: string,
  scenarioId: string | undefined,
  contractName: string
): string | null {
  const aepEvent = resolveAepEventFromFilterKey(filterKey, scenarioId)
  if (!aepEvent) return null
  if (contractName && looksLikeAepXdmEventName(contractName)) return contractName
  return aepEvent
}

function resolveEventFromDetailText(
  row: AuditRowContext,
  isAep: boolean,
  filterKey: string
): string {
  const gapDetailLines = (row.gap_details ?? []).map((item) =>
    typeof item === "string" ? item : JSON.stringify(item)
  )
  const fromDetail = parseExpectedEventFromDetailText(
    row.ui_details ?? "",
    row.details ?? "",
    ...gapDetailLines
  )
  if (!fromDetail) return ""
  if (isAep && filterKey) {
    const aepEvent = resolveAepEventFromFilterKey(filterKey, row.scenario_id)
    if (aepEvent && !looksLikeAepXdmEventName(fromDetail)) return aepEvent
  }
  return fromDetail
}

function resolvePlatformFilterEvent(
  row: AuditRowContext,
  flags: AuditPlatformFlags,
  filterKey: string,
  contractName: string
): string {
  if (!filterKey) return ""
  // AEP click/form contracts must show XDM eventTypes — never GA4-style
  // names like internalcampaignClick from a stale blueprint / Launch goal.
  if (flags.isAep) {
    return resolveAepPreferredEvent(filterKey, row.scenario_id, contractName) ?? ""
  }
  if (flags.isAdobe) {
    return resolveAdobeLaunchEventLabel(filterKey) ?? ""
  }
  return ""
}

/** Tracking Event column for AEP/GTM: expected event name (e.g. cta_click, form_start, scroll). */
export function resolveExpectedEventNameForRow(
  row: AuditRowContext,
  auditType: string
): string {
  const flags = auditPlatformFlags(auditType)
  const filterKey = resolveRowFilterKey(row)
  const contractName = readContractEventName(row)

  const fromPlatform = resolvePlatformFilterEvent(row, flags, filterKey, contractName)
  if (fromPlatform) return fromPlatform
  if (contractName) return contractName

  const fromDetail = resolveEventFromDetailText(row, flags.isAep, filterKey)
  if (fromDetail) return fromDetail

  if (flags.isGtm && filterKey) {
    const gtmEvent = resolveGtmFilterKeyEvent(row, filterKey)
    if (gtmEvent) return gtmEvent
  }

  const scenarioId = asString(row.scenario_id).toLowerCase()
  return resolveEventFromScenarioId(scenarioId, flags.isAep, flags.isAdobe) ?? "—"
}

/** Plain-language tracking nouns for CTA detail copy by audit platform. */
function resolveCtaTrackingNouns(platformOrScenarioId?: string): {
  calls: string
  event: string
  call: string
} {
  const raw = asString(platformOrScenarioId)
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

/** Beacon product name used in Detail copy (GTM/GA4, Adobe Analytics, AEP). */
function resolveBeaconProductLabel(platform?: string): string | null {
  const raw = asString(platform).trim().toLowerCase()
  if (!raw) return null
  if (raw.includes("aep") || raw.includes("websdk")) return "AEP"
  if (
    raw === "gtm" ||
    raw.includes("gtm") ||
    raw.startsWith("ga4_") ||
    raw.includes("ga4")
  ) {
    return "GTM/GA4"
  }
  if (
    raw === "adobe_launch" ||
    raw === "launch" ||
    raw === "adobe" ||
    raw.startsWith("cta_interaction_") ||
    raw.includes("adobe") ||
    raw.includes("launch")
  ) {
    return "Adobe Analytics"
  }
  return null
}

/** Rewrite GTM/GA4/Adobe/AEP Detail copy so it matches the audit platform. */
function rewriteDetailForPlatform(text: string, platform?: string): string {
  const trimmed = asString(text)
  if (!trimmed) return trimmed
  const beacon = resolveBeaconProductLabel(platform)
  let out = trimmed
  if (beacon) {
    out = out.replace(/GTM\/GA4|Adobe Analytics|AEP Web SDK/gi, beacon)
    out = out.replace(/AEP(?= (?:page view )?beacon)/gi, beacon)
  }
  const nouns = resolveCtaTrackingNouns(platform)
  if (nouns.calls === "GA4 calls" || !/GA4/i.test(out)) return out
  return out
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
  if (asString(uiDetails)) return undefined
  const id = asString(scenarioId).toLowerCase()
  if (!/^(aep_cta_|gtm_cta_|cta_interaction_)/.test(id)) return undefined
  const det = asString(details)
  if (!/prescriptive audit/i.test(det)) return undefined

  const meta = elementMetadata ?? {}
  const fromControl = asString(meta.control_label)
  const label = fromControl
    ? fromControl
    : parseCtaLabelFromScenarioTitle(scenarioTitle) ?? "this button"
  const section = firstString(meta.section_heading, meta.nearest_heading)
  const target = section ? `"${label}" in "${section}"` : `"${label}"`
  const nouns = resolveCtaTrackingNouns(auditType ?? id)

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
  const id = asString(scenarioId).toLowerCase()
  const filterKey = asString(elementMetadata?.interaction_filter_key)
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
  const id = asString(scenarioId).toLowerCase()
  const filterKey = asString(elementMetadata?.interaction_filter_key)
    .trim()
    .toLowerCase()
  if (SCOPED_PROBE_SCENARIO_RE.test(id)) return true
  if (filterKey && SCOPED_PROBE_FILTER_KEYS.has(filterKey)) return true
  const label = firstString(elementMetadata?.control_label, elementMetadata?.text)
  return Boolean(label && /Tracking calls after interaction:\s{0,10}\d{1,6}/i.test(asString(details)))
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
  const cleanLabel = asString(label)
  const cleanSection = asString(section)
  const kind = resolveScopedInteractionUi(scenarioId, elementMetadata).kind

  if (cleanLabel && cleanSection) return `"${cleanLabel}" in "${cleanSection}"`
  if (cleanLabel) return `"${cleanLabel}"`
  if (cleanSection) return `the ${kind} in "${cleanSection}"`
  return `this ${kind}`
}

function renderPageViewSimpleDetail(st: string, blob: string): string | undefined {
  if (st === "FAIL" || /not detected|missing ga4 page_view/i.test(blob)) {
    return "While loading this page, the page_view call did not occur."
  }
  if (st === "PASS") {
    return "The page_view call fired when this page loaded."
  }
  return undefined
}

function renderDuplicateEventsSimpleDetail(blob: string): string {
  if (/page_view/i.test(blob)) {
    return "A duplicate page_view call occurred while loading this page."
  }
  return "Duplicate GA4 calls occurred while loading this page."
}

function renderScrollSimpleDetail(st: string, blob: string): string | undefined {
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
  return undefined
}

function renderFormSimpleDetail(blob: string): string | undefined {
  if (/returned no results|could not be performed/i.test(blob)) {
    return "Form tracking could not be tested in this automated session."
  }
  if (/no ga4 form_start|no form_start was detected/i.test(blob)) {
    return "While interacting with the form on this page, no form_start GA4 call was observed."
  }
  if (/forms detected:\s*0|no form was detected|no forms detected/i.test(blob)) {
    return "No form was detected on this page."
  }
  return undefined
}

type CtaNouns = { calls: string; event: string; call: string }

function clickWhilePhrase(
  isScopedProbe: boolean,
  action: string,
  target: string
): string {
  return isScopedProbe ? `While ${action} ${target}` : `While clicking ${target}`
}

function renderClickSimpleDetail(options: {
  id: string
  details: string
  blob: string
  st: string
  elementMetadata: Record<string, unknown> | null | undefined
  scenarioTitle: string | undefined
  evidence?: string[]
  nouns: CtaNouns
  isScopedProbe: boolean
}): string | undefined {
  const {
    id,
    details,
    blob,
    st,
    elementMetadata,
    scenarioTitle,
    evidence,
    nouns,
    isScopedProbe,
  } = options
  const label = resolveDetailControlLabel(details, elementMetadata, scenarioTitle, evidence)
  const section = firstString(elementMetadata?.section_heading, elementMetadata?.nearest_heading)
  const action = isScopedProbe
    ? resolveScopedInteractionActionPhrase(id, elementMetadata)
    : "clicking"
  let target: string
  if (isScopedProbe) {
    target = formatScopedInteractionTarget(label, section, id, elementMetadata)
  } else if (label === "this button") {
    target = "the button"
  } else {
    target = `"${label}"`
  }
  const whilePhrase = clickWhilePhrase(isScopedProbe, action, target)

  const trackingMatch = /Tracking calls after interaction:\s{0,10}(\d{1,6})/i.exec(details)
  if (trackingMatch && st === "PASS") {
    const count = Number.parseInt(trackingMatch[1], 10)
    const callWord = count === 1 ? nouns.call : nouns.calls
    return `${whilePhrase}, ${count} ${callWord} were observed.`
  }

  if (/Expected GA4\/data layer event/i.test(blob)) {
    if (
      /observed:/i.test(blob) &&
      !/No data layer pushes or GA4 collect hits captured after interaction/i.test(blob)
    ) {
      return `${whilePhrase}, no matching ${nouns.call} was observed for this interaction.`
    }
    return `${whilePhrase}, no ${nouns.calls} were observed.`
  }

  if (
    /no GA4 collect hit was detected|no tracking fired|Tracking calls after interaction:\s*0|missing_tracking|No analytics beacons or data layer pushes captured after interaction|No s\.tl\(\) link tracking/i.test(
      blob
    )
  ) {
    return `${whilePhrase}, no ${nouns.calls} were observed.`
  }

  if (/wrong tracking event|wrong_event|unexpected ga4 event/i.test(blob)) {
    return `${whilePhrase}, the wrong ${nouns.event} fired.`
  }

  if (/more than one tracking|duplicate_tracking|multiple matching ga4/i.test(blob)) {
    return `${whilePhrase}, more than one ${nouns.call} was observed.`
  }

  const ctaMatch = /\bCTA\s{1,10}"([^"]{1,120})"/i.exec(details)
  if (ctaMatch?.[1]?.trim()) {
    const ctaTarget = `"${ctaMatch[1].trim()}"`
    return `${clickWhilePhrase(isScopedProbe, action, ctaTarget)}, no ${nouns.calls} were observed.`
  }
  return undefined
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
  const st = asString(status).toUpperCase()
  const gapText = (gapDetails ?? [])
    .map((g) => (typeof g === "string" ? g : JSON.stringify(g)))
    .join(" ")
  const blob = `${details} ${gapText}`.trim()
  const nouns = resolveCtaTrackingNouns(auditType ?? id)

  if (id === "ga4_page_view_coverage") {
    return renderPageViewSimpleDetail(st, blob)
  }

  if (id === "ga4_duplicate_events") {
    return renderDuplicateEventsSimpleDetail(blob)
  }

  if (SCROLL_SCENARIO_RE.test(id)) {
    return renderScrollSimpleDetail(st, blob)
  }

  if (FORM_SCENARIO_RE.test(id) || id === "form_tracking_analysis") {
    return renderFormSimpleDetail(blob)
  }

  const isClick =
    CTA_SCENARIO_RE.test(id) ||
    INTERNAL_CAMPAIGN_RE.test(id) ||
    /click_to_phone|click_to_whatsapp|image_click|logo_home|card_click|button_click|text_link|cta_tracking|scoped_interaction_/.test(
      id
    )
  const isScopedProbe = isScopedProbeRow(id, details, elementMetadata)

  if (isScopedProbe || isClick) {
    return renderClickSimpleDetail({
      id,
      details,
      blob,
      st,
      elementMetadata,
      scenarioTitle,
      evidence,
      nouns,
      isScopedProbe,
    })
  }

  return undefined
}

/** Detail text shown in the audit results table (prefers live evidence, then ui_details). */
type AuditDetailDisplayArgs = {
  gapDetails: unknown[] | undefined
  elementMetadata: Record<string, unknown> | null | undefined
  scenarioTitle: string | undefined
  observed: Record<string, unknown> | null
}

function parseAuditDetailDisplayArgs(
  gapDetailsOrMetadata?: unknown[] | Record<string, unknown> | null,
  observedOrTitle?: Record<string, unknown> | string | null,
  observedContract?: Record<string, unknown> | null
): AuditDetailDisplayArgs {
  const gapDetails = Array.isArray(gapDetailsOrMetadata) ? gapDetailsOrMetadata : undefined
  const elementMetadata = Array.isArray(gapDetailsOrMetadata)
    ? null
    : gapDetailsOrMetadata
  const scenarioTitle =
    typeof observedOrTitle === "string" ? observedOrTitle : undefined
  const observedFromTitle =
    observedOrTitle &&
    typeof observedOrTitle === "object" &&
    !Array.isArray(observedOrTitle)
      ? observedOrTitle
      : null
  return {
    gapDetails,
    elementMetadata,
    scenarioTitle,
    observed: observedContract ?? observedFromTitle,
  }
}

function formatGapDetailsJoined(gapDetails: unknown[] | undefined): string {
  return (gapDetails ?? [])
    .map((g) => {
      if (typeof g === "string") return g.trim()
      if (g && typeof g === "object") return JSON.stringify(g)
      return asString(g)
    })
    .filter(Boolean)
    .join("\n")
}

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
  const { gapDetails, elementMetadata, scenarioTitle, observed } =
    parseAuditDetailDisplayArgs(gapDetailsOrMetadata, observedOrTitle, observedContract)

  const id = asString(scenarioId).toLowerCase()
  const platformHint = auditType ?? id
  const ui = rewriteDetailForPlatform(asString(uiDetails), platformHint)
  const det = rewriteDetailForPlatform(asString(details), platformHint)

  const live = renderLiveDetailForScenario(id, ui, det, gapDetails, observed)
  if (live) return rewriteDetailForPlatform(live, platformHint)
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
  if (plain) return rewriteDetailForPlatform(plain, platformHint)

  const fallback = AUDIT_DETAIL_FALLBACK_BY_SCENARIO[id]
  if (fallback) return fallback

  const gapJoined = formatGapDetailsJoined(gapDetails)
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
  const id = asString(scenarioId).toLowerCase()
  const mapped = AUDIT_DETAIL_EXPECTED_BY_SCENARIO[id]
  if (mapped) return mapped
  return asString(recommendation)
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
  if (asString(status).toUpperCase() !== "WARN") {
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
  const resolved = resolveInteractionLabelRaw(
    details,
    evidence,
    scenarioTitle,
    elementMetadata
  )
  return fallbackText(toPlainDisplayLabel(resolved), resolved)
}

function labelFromSourceText(src: string): string | undefined {
  // Probe telemetry ("Tracking calls after interaction: 0") must not be parsed as a label.
  if (/tracking calls after interaction/i.test(src)) return undefined
  const cta = /\bCTA\s{1,10}"([^"]{1,120})"/i.exec(src)
  if (cta?.[1]?.trim()) return cta[1].trim()
  // Probe rows carry their control label as a "Control: <label>" evidence line.
  const control = /^Control:\s{0,10}(.{1,200})$/im.exec(src)
  if (control?.[1]?.trim()) return control[1].trim().slice(0, 120)
  const quoted = /(?:^|[\n•]\s{0,10})Interaction:\s{0,10}(.{1,200})$/im.exec(src)
  if (quoted?.[1]?.trim()) return quoted[1].trim().slice(0, 120)
  const form = /\bform\s{1,10}"([^"]{1,120})"/i.exec(src)
  if (form?.[1]?.trim()) return form[1].trim()
  return undefined
}

function resolveInteractionLabelRaw(
  details?: string,
  evidence?: string[],
  scenarioTitle?: string,
  elementMetadata?: Record<string, unknown> | null
): string {
  const meta =
    elementMetadata && typeof elementMetadata === "object" ? elementMetadata : null
  const fromMeta = firstString(meta?.control_label, meta?.text)
  if (fromMeta) return fromMeta.slice(0, 120)

  const sources = [
    asString(details),
    ...(evidence ?? []).map((e) => asString(e)),
  ]
  for (const src of sources) {
    const fromSrc = labelFromSourceText(src)
    if (fromSrc) return fromSrc
  }

  const det = asString(details)
  const bullet = /^•\s{0,10}Interaction:\s{0,10}(.{1,200})$/im.exec(det)
  if (bullet?.[1]?.trim()) return bullet[1].trim().slice(0, 120)

  const title = asString(scenarioTitle)
  // Never render an em dash in the Interaction column; fall back to scenario title.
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
  const id = asString(scenarioId).toLowerCase()
  const cat = asString(category).toLowerCase()
  const title = asString(scenarioTitle).toLowerCase()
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
    const m = /href[=:]?\s{0,10}["']?([^"'\s,)]{1,500})/i.exec(asString(p))
    if (m?.[1]) return m[1]
    const url = /https?:\/\/[^\s"')]{1,500}/i.exec(asString(p))
    if (url?.[0]) return url[0]
  }
  return undefined
}

function parseElementClass(...parts: string[]): string | undefined {
  for (const p of parts) {
    const m = /class="([^"]{1,200})"/i.exec(asString(p))
    if (m?.[1]) return m[1]
  }
  return undefined
}

function parseSectionHeading(...parts: string[]): string | undefined {
  for (const p of parts) {
    const s = asString(p)
    // From CTA engine button_info: [section="Grow with Confidence"]
    const m = /\[section="([^"]{1,120})"\]/i.exec(s)
    if (m?.[1]?.trim()) return m[1].trim().slice(0, 120)
    const mSec = /Section:\s{0,10}"([^"]{1,120})"/i.exec(s)
    if (mSec?.[1]?.trim()) return mSec[1].trim().slice(0, 120)
    const m2 = /section heading:\s{0,10}(?:"([^"]{1,120})"|(\S.{0,119}))$/i.exec(s)
    const heading = m2?.[1]?.trim() ? m2[1] : m2?.[2]?.trim() ? m2[2] : ""
    if (heading) return heading.slice(0, 120)
  }
  return undefined
}

function formatPlacementId(raw: string): string {
  const id = asString(raw)
  if (!id) return ""
  if (id.includes("_")) return id
  return id.charAt(0).toUpperCase() + id.slice(1).toLowerCase()
}

function readClickMetadataFromElementMeta(
  meta: Record<string, unknown> | null | undefined
): { section?: string; cta?: string; placement?: string } {
  if (!meta || typeof meta !== "object") return {}
  const section = firstString(meta.section_heading, meta.nearest_heading)
  const cta = asString(meta.control_label)
  const placement = formatPlacementId(asString(meta.placement_id))
  return {
    section: section ?? undefined,
    cta: cta ?? undefined,
    placement: placement ?? undefined,
  }
}

/** CTA placement zone from audit evidence (header, hero/banner, card, etc.). */
function parsePlacement(...parts: string[]): string | undefined {
  for (const p of parts) {
    const s = asString(p)
    const m = /Placement:\s{0,10}"([^"]{1,80})"/i.exec(s)
    if (m?.[1]?.trim()) return m[1].trim().slice(0, 80)
    const m2 = /\[placement="([^"]{1,80})"\]/i.exec(s)
    if (m2?.[1]?.trim()) return m2[1].trim().slice(0, 80)
  }
  return undefined
}

function parseCtaLabelFromRow(row: AuditRowContext): string | undefined {
  const fromTitle = parseCtaLabelFromScenarioTitle(row.scenario_title)
  if (fromTitle) return fromTitle
  const sources = [
    asString(row.details),
    asString(row.ui_details),
    ...(row.evidence ?? []).map((e) => asString(e)),
  ]
  for (const src of sources) {
    const cta = /\bCTA\s{1,10}"([^"]{1,120})"/i.exec(src)
    if (cta?.[1]?.trim()) return cta[1].trim().slice(0, 120)
    const target = /Target Element:\s{0,20}<[^>]{1,200}>\s{0,10}"([^"]{1,120})"/i.exec(src)
    if (target?.[1]?.trim()) return target[1].trim().slice(0, 120)
    const target2 = /Target Element:\s{0,20}.{0,200}"([^"]{1,120})"/i.exec(src)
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
  const filterKey = asString(row.interaction_filter_key).toLowerCase()
  const scenarioId = asString(row.scenario_id).toLowerCase()
  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  return type === "Scroll" || filterKey === "scroll" || scenarioId.includes("scroll")
}

/** Whether Adobe Launch should show Metadata (tag/control context) for this row. */
function isLaunchTagMetadataAllowed(row: AuditRowContext): boolean {
  if (isScrollInteractionRow(row)) return false

  const filterKey = asString(row.interaction_filter_key).toLowerCase()
  if (filterKey) return LAUNCH_METADATA_FILTER_KEYS.has(filterKey)

  const scenarioId = asString(row.scenario_id).toLowerCase()
  if (scenarioAllowsLaunchTagMetadata(scenarioId)) return true

  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  return type === "Click" || type === "Search" || type === "Form"
}

function scenarioAllowsLaunchTagMetadata(scenarioId: string): boolean {
  return (
    scenarioId.includes("dropdown") ||
    scenarioId.includes("tabs") ||
    scenarioId.includes("search") ||
    scenarioId.includes("form") ||
    scenarioId === "button_click_tracking" ||
    scenarioId.startsWith("cta_interaction_") ||
    /^button_click/.test(scenarioId)
  )
}

function formatClickMetadataParts(parts: {
  placement?: string
  section?: string
  cta?: string
}): string {
  const out: string[] = []
  if (parts.placement) out.push(`Placement: ${parts.placement}`)
  if (parts.section) out.push(`Section: "${parts.section}"`)
  if (parts.cta) out.push(`CTA: "${parts.cta}"`)
  return out.join(" | ")
}

function clickMetadataFromElementObject(
  meta: Record<string, unknown>
): string {
  return formatClickMetadataParts({
    placement: absentIfBlank(formatPlacementId(asString(meta.placement_id))),
    section: absentIfBlank(asString(meta.section_heading)),
    cta: absentIfBlank(toPlainDisplayLabel(firstString(meta.control_label, meta.text))),
  })
}

function clickMetadataFromEvidenceSources(row: AuditRowContext): string {
  const sources = [row.details ?? "", row.recommendation ?? "", ...(row.evidence ?? [])]
  const metaFields = readClickMetadataFromElementMeta(row.element_metadata)
  return formatClickMetadataParts({
    placement: parsePlacement(...sources) ?? metaFields.placement,
    section: parseSectionHeading(...sources) ?? metaFields.section,
    cta:
      parseCtaLabelFromRow(row) ??
      parseCtaLabelFromEvidence(row.evidence) ??
      metaFields.cta,
  })
}

function clickMetadataFallbackLabel(row: AuditRowContext): string {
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

/** Metadata for Click rows: placement zone, section heading, and CTA label. */
export function buildClickMetadataSummary(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  if (meta) {
    const fromMeta = clickMetadataFromElementObject(meta)
    if (fromMeta) return fromMeta
  }

  const fromSources = clickMetadataFromEvidenceSources(row)
  if (fromSources) return fromSources
  return clickMetadataFallbackLabel(row)
}

function isInfrastructureScenarioId(scenarioId?: string): boolean {
  const sid = asString(scenarioId).toLowerCase()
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
  const v = asString(value)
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
  const placementId = asString(meta.placement_id)
  const section = asString(meta.section_heading)
  const rawLabel = firstString(meta.control_label, meta.text)
  const selector = asString(meta.selector)
  const interactionKind = asString(meta.interaction_kind)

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
  return asString(details)
    .replace(/^\[[^\]]{1,200}\]\s{0,10}/, "")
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
    firstString(row.details, row.ui_details)
  )
  if (details) parts.push(details.slice(0, 160))

  const evidence = row.evidence ?? []
  const beaconCount = countBeaconEvidence(evidence)
  if (beaconCount > 0) {
    parts.push(`Evidence items: ${beaconCount}`)
  }

  parts.push(...hostPathMetadataParts(meta, pageUrl, row.source_url))
  return parts.filter(Boolean).join(" | ")
}

function hostPathMetadataParts(
  meta: Record<string, unknown> | null,
  pageUrl?: string,
  sourceUrl?: string
): string[] {
  const metaHost = asString(meta?.page_host)
  const metaPath = asString(meta?.page_path)
  if (metaHost) {
    return [`Host: ${metaHost}`, `Page: ${metaPath ?? "/"}`]
  }
  const page = firstString(pageUrl, sourceUrl)
  if (!page) return []
  try {
    const u = new URL(page)
    const parts: string[] = []
    if (u.host) parts.push(`Host: ${u.host}`)
    parts.push(`Page: ${u.pathname ?? "/"}${u.search ? u.search : ""}`)
    return parts
  } catch {
    return [`Page: ${page.slice(0, 80)}`]
  }
}

function buildFormMetadataSummary(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}
  const label = toPlainDisplayLabel(resolveFormMetadataLabel(row))
  const section = resolveMetadataSection(row, meta)
  if (label) {
    return formatLabelWithSection(label, section, "form") ?? "Not Applicable"
  }
  return fallbackText(buildStructuredElementMetadata(row), "Not Applicable")
}

function buildSearchMetadataSummary(row: AuditRowContext): string {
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
    row.details ?? "",
    row.recommendation ?? "",
    ...(row.evidence ?? [])
  )
  if (section) return `Section: "${section}"`
  return fallbackText(buildStructuredElementMetadata(row), "Not Applicable")
}

function buildTabsMetadataSummary(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : {}
  const label = toPlainDisplayLabel(resolveControlMetadataLabel(row))
  const section = resolveMetadataSection(row, meta)
  if (label) {
    return formatLabelWithSection(label, section, "tab") ?? "Not Applicable"
  }
  return fallbackText(buildStructuredElementMetadata(row), "Not Applicable")
}

function buildDropdownMetadataSummary(row: AuditRowContext): string {
  const clickMeta = buildClickMetadataSummary(row)
  if (clickMeta && clickMeta !== "-") return clickMeta
  return fallbackText(buildStructuredElementMetadata(row), "Not Applicable")
}

function isScopedMetadataFilterKey(filterKey: string): boolean {
  return (
    filterKey === "filters" ||
    filterKey === "popup" ||
    filterKey === "location" ||
    SCOPED_PROBE_FILTER_KEYS.has(filterKey)
  )
}

function matchesFormMetadataRoute(
  type: string,
  filterKey: string,
  scenarioId: string
): boolean {
  return type === "Form" || filterKey === "form" || scenarioId.includes("form")
}

function matchesSearchMetadataRoute(
  type: string,
  filterKey: string,
  scenarioId: string
): boolean {
  return type === "Search" || filterKey === "search" || scenarioId.includes("search")
}

function buildTypedMetadataSummary(
  row: AuditRowContext,
  type: string,
  filterKey: string,
  scenarioId: string
): string | null {
  if (matchesFormMetadataRoute(type, filterKey, scenarioId)) {
    return buildFormMetadataSummary(row)
  }
  if (matchesSearchMetadataRoute(type, filterKey, scenarioId)) {
    return buildSearchMetadataSummary(row)
  }
  if (filterKey === "dropdown" || scenarioId.includes("dropdown")) {
    return buildDropdownMetadataSummary(row)
  }
  if (filterKey === "tabs" || scenarioId.includes("tabs")) {
    return buildTabsMetadataSummary(row)
  }
  if (!isScopedMetadataFilterKey(filterKey)) return null
  const scoped = buildScopedInteractionMetadataSummary(row, type)
  if (scoped && scoped !== "Not Applicable") return scoped
  return null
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
  const filterKey = asString(row.interaction_filter_key).toLowerCase()
  const scenarioId = asString(row.scenario_id).toLowerCase()

  const typed = buildTypedMetadataSummary(row, type, filterKey, scenarioId)
  if (typed) return typed

  // Button / click: prefer CTA tag metadata (placement / section / label).
  const clickMeta = buildClickMetadataSummary(row)
  if (clickMeta && clickMeta !== "-") return clickMeta

  const structured = buildStructuredElementMetadata(row)
  if (structured) return structured

  return "Not Applicable"
}

function toCamelCase(str: string): string {
  return asString(str)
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
  const fromPaths = contextWrapperFromPaths(metric)
  if (fromPaths) return fromPaths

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

function contextWrapperFromPaths(metric: GoalMetricSpec): string | null {
  const paths = [...metric.eventPaths, ...metric.dimensions.flatMap((d) => d.datalayerPaths)]
  const counts: Record<string, number> = {}
  for (const path of paths) {
    if (typeof path !== "string" || !path.includes(".")) continue
    const ctx = path.split(".")[0]?.trim()
    if (ctx) counts[ctx] = (counts[ctx] ?? 0) + 1
  }
  const entries = Object.entries(counts)
  if (entries.length === 0) return null
  return entries.sort(([, a], [, b]) => b - a)[0][0]
}

function internalCampaignPropertyKey(n: string): string | null {
  if (n.includes("category")) return "category"
  if (n.includes("title")) return "title"
  if (n.includes("cta") && n.includes("text")) return "ctatext"
  if (n.includes("slot")) return "slot"
  return null
}

function formPropertyKey(n: string): string | null {
  if (n === "form name") return "name"
  if (n === "form category") return "category"
  return null
}

function propertyKeyForDimension(dimensionName: string, wrapper: string): string {
  const n = dimensionName.trim().toLowerCase()
  if (wrapper === "internalCampaign") {
    return internalCampaignPropertyKey(n) ?? toCamelCase(dimensionName)
  }
  if (wrapper === "form") {
    return formPropertyKey(n) ?? toCamelCase(dimensionName)
  }
  if (wrapper === "search" && n.includes("keyword")) return "keyword"
  return toCamelCase(dimensionName)
}

function pathKeyFromDatalayerPaths(paths: string[]): string | null {
  for (const p of paths) {
    if (!p.includes(".")) continue
    const key = p.split(".")[1]
    if (key) return key
  }
  return null
}

function resolvePropertySubstitution(
  key: string,
  substitutions: Record<string, string>
): string | undefined {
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

function applyDimensionProperties(
  metric: GoalMetricSpec,
  wrapper: string,
  substitutions: Record<string, string>
): Record<string, string> {
  const properties: Record<string, string> = {}
  for (const dim of metric.dimensions) {
    const key = pathKeyFromDatalayerPaths(dim.datalayerPaths) ?? propertyKeyForDimension(dim.name, wrapper)
    properties[key] = resolvePropertySubstitution(key, substitutions) ?? `<${dim.name}>`
  }
  return properties
}

function applyEventPathProperties(
  metric: GoalMetricSpec,
  substitutions: Record<string, string>,
  properties: Record<string, string>
): void {
  for (const path of metric.eventPaths) {
    if (!path.includes(".")) continue
    const key = path.split(".")[1]
    if (!key || properties[key]) continue
    properties[key] = resolvePropertySubstitution(key, substitutions) ?? `<${key}>`
  }
}

function applyLinkTextFallbackProperties(
  substitutions: Record<string, string>,
  properties: Record<string, string>
): void {
  const label = firstString(
    substitutions.link_text,
    substitutions.linkText,
    substitutions.ctatext
  )
  if (!label) return
  properties.link_text = label
  properties.link_url = substitutions.link_url ?? substitutions.linkUrl ?? "<Click URL>"
}

function buildPropertiesFromMetric(
  metric: GoalMetricSpec,
  wrapper: string,
  substitutions: Record<string, string>
): Record<string, string> {
  const properties = applyDimensionProperties(metric, wrapper, substitutions)

  if (Object.keys(properties).length === 0 && metric.eventPaths.length > 0) {
    applyEventPathProperties(metric, substitutions, properties)
  }

  if (Object.keys(properties).length === 0) {
    applyLinkTextFallbackProperties(substitutions, properties)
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
  return pageLoad ?? { event: isGtm ? "page_view" : "pageLoad" }
}

function technicalFixCodeForPlatform(
  dataLayerObj: Record<string, unknown>,
  platform: AuditDeployPlatform
): string {
  const jsonString = JSON.stringify(dataLayerObj, null, 2)
  if (platform === "aep_websdk") {
    return `alloy("sendEvent", ${JSON.stringify({ xdm: dataLayerObj }, null, 2)});`
  }
  const pushFn = platform === "gtm" ? "dataLayer.push" : "adobeDataLayer.push"
  return `${pushFn}(${jsonString});`
}

function resolveFallbackTechnicalFixPlatform(
  isGtm: boolean,
  platform?: AuditDeployPlatform
): AuditDeployPlatform {
  return platform ?? (isGtm ? "gtm" : "adobe_launch")
}

function buildFilterKeyFallbackTechnicalFix(
  filterKey: string,
  options: {
    isGtm: boolean
    platform?: AuditDeployPlatform
    interactionLabel: string
    scenarioId?: string
    pageUrl?: string
    details?: string
    recommendation?: string
    evidence?: string[]
  }
): { snippet: string; available: boolean } | null {
  const platform = resolveFallbackTechnicalFixPlatform(options.isGtm, options.platform)
  const href =
    parseHrefFromText(
      options.details ?? "",
      options.recommendation ?? "",
      ...(options.evidence ?? [])
    ) ?? "<Click URL>"
  const label =
    options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"
  const dataLayerObj = buildFallbackDataLayerFromFilterKey(filterKey, platform === "gtm", {
    label,
    href,
    scenarioId: options.scenarioId,
    pageUrl: options.pageUrl,
  })
  if (!dataLayerObj) return null
  return {
    snippet: formatTechnicalFixWithDeploymentGuidance(
      technicalFixCodeForPlatform(dataLayerObj, platform),
      platform
    ),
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
      options.details ?? "",
      options.recommendation ?? "",
      ...(options.evidence ?? [])
    ) ?? "<Click URL>"
  const label =
    options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"
  const dataLayerObj = buildDefaultTechnicalFixDataLayerObject(
    options.interactionType ?? "Page Load",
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
  const code = asString(codeSnippet)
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
      options.details ?? "",
      options.recommendation ?? "",
      ...(options.evidence ?? [])
    ) ?? "<Click URL>"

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
  const u = asString(rawStatus).toUpperCase()
  return u === "FAIL" || u === "WARN" || u === "ORPHAN"
}

export function resolveRowInteractionFilterKey(row: AuditRowContext): string {
  const meta =
    row.element_metadata && typeof row.element_metadata === "object"
      ? row.element_metadata
      : null
  const finalKey = firstString(row.final_interaction_filter_key, row.runtime_interaction_filter_key, meta?.final_interaction_filter_key, meta?.runtime_interaction_filter_key)
  if (finalKey) return finalKey
  const storedKey = asString(row.interaction_filter_key)
  if (storedKey) return storedKey
  return (
    resolveInteractionFilterKeySync(row.scenario_id, row.element_metadata) ?? ""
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
      ? row.element_metadata
      : null
  const detectedKey = firstString(row.detected_interaction_filter_key, meta?.detected_interaction_filter_key)
  const source = asString(meta?.classification_source).toLowerCase()
  if (!finalFilterKey || !detectedKey || finalFilterKey === detectedKey) return metadata
  if (source !== "runtime_beacon_override") return metadata
  const finalLabel = fallbackText(getFilterKeyLabelSync(finalFilterKey), finalFilterKey)
  const detectedLabel = fallbackText(getFilterKeyLabelSync(detectedKey), detectedKey)
  const note = `Runtime classification: ${finalLabel} (detected as ${detectedLabel})`
  if (!metadata || metadata === "Not Applicable") return note
  return `${metadata} | ${note}`
}

function resolveEnrichInteractionLabel(
  row: AuditRowContext,
  auditType: string
): string {
  if (usesScopedInteractionMetadata(auditType)) {
    return resolveExpectedEventNameForRow(row, auditType)
  }
  const parsed = parseInteractionLabel(
    row.details,
    row.evidence,
    row.scenario_title,
    row.element_metadata
  )
  if (parsed !== "—" && parsed.trim()) return parsed
  return firstString(row.scenario_title, row.scenario_id, row.category, "Issue")
}

function resolveEnrichTechnicalFix(
  row: AuditRowContext,
  auditType: string,
  filterKey: string,
  interaction: string,
  pageUrl: string | undefined
): { technicalFix: string; technicalFixAvailable: boolean } {
  if (!shouldShowTechnicalFix(row.status)) {
    return { technicalFix: "", technicalFixAvailable: false }
  }
  const expectedContract = readExpectedContract(row)
  if (expectedContract) {
    const platform = resolveAuditDeployPlatform(auditType, expectedContract)
    const technicalFix = contractToTechnicalFix(expectedContract, platform)
    return {
      technicalFix,
      technicalFixAvailable: Boolean(technicalFix.trim()),
    }
  }
  if (!filterKey) {
    return { technicalFix: "", technicalFixAvailable: false }
  }
  // Include page_load / scroll — Technical Fix applies to all interactions.
  const platform = resolveAuditDeployPlatform(auditType)
  const fallback = buildFilterKeyFallbackTechnicalFix(filterKey, {
    isGtm: platform === "gtm",
    platform,
    interactionLabel: interaction,
    scenarioId: row.scenario_id,
    pageUrl,
    details: row.details,
    recommendation: row.recommendation,
    evidence: row.evidence,
  })
  if (!fallback?.available) {
    return { technicalFix: "", technicalFixAvailable: false }
  }
  return { technicalFix: fallback.snippet, technicalFixAvailable: true }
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
  const interaction = resolveEnrichInteractionLabel(row, auditType)
  const metadata = usesScopedInteractionMetadata(auditType)
    ? buildScopedInteractionMetadataSummary(row, interactionType, pageUrl)
    : buildMetadataSummary(row, pageUrl)
  const metadataWithClassification = appendRuntimeClassificationNote(
    metadata,
    row,
    filterKey
  )
  const { technicalFix, technicalFixAvailable } = resolveEnrichTechnicalFix(
    row,
    auditType,
    filterKey,
    interaction,
    pageUrl
  )

  return {
    interactionType,
    interaction,
    metadata: metadataWithClassification,
    issueType: issueTypeLabel,
    technicalFix,
    technicalFixAvailable,
  }
}

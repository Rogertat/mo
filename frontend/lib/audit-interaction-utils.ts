/**
 * Derives interaction columns and Technical Fix snippets for audit result rows (all sites).
 * Technical Fix is built from Define Goals metrics/dimensions when a project is linked.
 */

export type GoalMetricSpec = {
  goalName: string
  kpiCategoryName: string
  kpiName: string
  metricId: number
  metricName: string
  eventName: string
  dimensions: Array<{ name: string; datalayerPaths: string[] }>
  eventPaths: string[]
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

/** Detail text shown in the audit results table (prefers ui_details, then scenario copy). */
export function getAuditDetailDisplay(
  scenarioId?: string,
  uiDetails?: string,
  details?: string
): string {
  const id = String(scenarioId || "").trim().toLowerCase()
  const mapped = AUDIT_DETAIL_UI_BY_SCENARIO[id]
  if (mapped) return mapped

  const ui = String(uiDetails || "").trim()
  if (ui) return ui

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
  status?: string
): string {
  const current = getAuditDetailDisplay(scenarioId, uiDetails, details)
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
  scenarioTitle?: string
): string {
  const sources = [
    String(details || ""),
    ...(evidence || []).map((e) => String(e)),
  ]
  for (const src of sources) {
    const cta = src.match(/\bCTA\s+"([^"]+)"/i)
    if (cta?.[1]?.trim()) return cta[1].trim()
    const quoted = src.match(/interaction:\s*([^\n•]+)/i)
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

  const fallback = parseInteractionLabel(row.details, row.evidence, row.scenario_title)
  if (fallback && fallback !== "Issue" && !/button click tracking/i.test(fallback)) {
    return `CTA: "${fallback}"`
  }
  return "-"
}

export function buildMetadataSummary(
  row: AuditRowContext,
  pageUrl?: string
): string {
  const type = deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
  if (type === "Click") {
    return buildClickMetadataSummary(row)
  }

  const label = parseInteractionLabel(row.details, row.evidence, row.scenario_title)
  const parts: string[] = []

  if (label !== "—" && label !== "Issue") {
    parts.push(
      type === "Form"
        ? `Form: "${label}"`
        : `Element: ${type.toLowerCase()} "${label}"`
    )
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
    return det ? det.slice(0, 200) : "Context captured during automated page interaction"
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

/** Flatten project goals API payload into metric specs for snippet generation. */
export function extractGoalMetricsFromProject(projectData: unknown): GoalMetricSpec[] {
  const out: GoalMetricSpec[] = []
  const data = projectData as { goals?: unknown[] }
  const goals = Array.isArray(data?.goals) ? data.goals : []

  goals.forEach((g: any) => {
    const goalName = String(g?.goal_name || g?.name || "")
    const cats = Array.isArray(g?.kpi_categories) ? g.kpi_categories : []
    cats.forEach((c: any) => {
      const kpiCategoryName = String(c?.kpi_category_name || c?.name || "")
      const kpis = Array.isArray(c?.kpis) ? c.kpis : []
      kpis.forEach((k: any) => {
        const kpiName = String(k?.kpi_name || k?.name || "")
        const metrics = Array.isArray(k?.metrics) ? k.metrics : []
        const kpiDimensions = Array.isArray(k?.dimensions) ? k.dimensions : []
        const dimSpecs = kpiDimensions.map((d: any) => {
          const paths: string[] = []
          const evars = Array.isArray(d?.evars) ? d.evars : []
          evars.forEach((ev: any) => {
            const p = ev?.data_layer_path || ev?.datalayer_path
            if (Array.isArray(p)) paths.push(...p.filter((x) => typeof x === "string"))
          })
          return {
            name: String(d?.dimension_name || d?.name || "").trim(),
            datalayerPaths: paths,
          }
        })

        metrics.forEach((m: any) => {
          const events = Array.isArray(m?.events) ? m.events : []
          const eventPaths = events.flatMap((ev: any) => {
            const p = ev?.datalayer_path || ev?.data_layer_path
            return Array.isArray(p) ? p.filter((x): x is string => typeof x === "string") : []
          }) as string[]
          const firstEv = events[0]
          const eventName =
            String(
              firstEv?.datalayer_event_name ||
                firstEv?.event_datalayer_event_name ||
                m?.datalayer_event_name ||
                ""
            ).trim() || toCamelCase(String(m?.metric_name || ""))

          if (!eventName) return

          out.push({
            goalName,
            kpiCategoryName,
            kpiName,
            metricId: Number(m?.metric_id || 0),
            metricName: String(m?.metric_name || "").trim(),
            eventName,
            dimensions: dimSpecs.filter((d: { name: string }) => d.name),
            eventPaths,
          })
        })
      })
    })
  })

  return out
}

function scoreMetricMatch(
  metric: GoalMetricSpec,
  scenarioId: string,
  category: string,
  interactionType: string
): number {
  const name = metric.metricName.toLowerCase()
  const event = metric.eventName.toLowerCase()
  const id = scenarioId.toLowerCase()
  const cat = category.toLowerCase()
  let score = 0

  if (CTA_SCENARIO_RE.test(id) || CTA_SCENARIO_RE.test(cat)) {
    if (/cta|button|link click/i.test(name)) score += 10
    if (/cta|click/i.test(event)) score += 8
    if (name.includes("internal campaign")) score -= 5
  }
  if (INTERNAL_CAMPAIGN_RE.test(id) || INTERNAL_CAMPAIGN_RE.test(cat)) {
    if (/internal campaign/i.test(name)) score += 12
    if (event.includes("internalcampaign")) score += 10
  }
  if (FORM_SCENARIO_RE.test(id) || interactionType === "Form") {
    if (/form/i.test(name)) score += 10
    if (/form/i.test(event)) score += 8
    if (id.includes("form_start") && /start/i.test(name)) score += 6
    if (id.includes("submit") && /submit|complete/i.test(name)) score += 6
  }
  if (SCROLL_SCENARIO_RE.test(id) || interactionType === "Scroll") {
    if (/scroll/i.test(name)) score += 10
  }
  if (VIDEO_SCENARIO_RE.test(id) || interactionType === "Video") {
    if (/video/i.test(name)) score += 10
  }
  if (SEARCH_SCENARIO_RE.test(id) || interactionType === "Search") {
    if (/search/i.test(name)) score += 10
  }

  return score
}

export function findMatchingGoalMetric(
  metrics: GoalMetricSpec[],
  row: AuditRowContext
): GoalMetricSpec | null {
  if (!metrics.length) return null
  const interactionType = deriveInteractionType(
    row.scenario_id,
    row.category,
    row.scenario_title
  )
  const id = String(row.scenario_id || "")
  const cat = String(row.category || "")

  let best: GoalMetricSpec | null = null
  let bestScore = 0
  for (const m of metrics) {
    const s = scoreMetricMatch(m, id, cat, interactionType)
    if (s > bestScore) {
      bestScore = s
      best = m
    }
  }
  return bestScore >= 6 ? best : null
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

/** Format Technical Fix as numbered deployment steps with the data layer code in Step 1. */
export function formatTechnicalFixWithDeploymentGuidance(
  codeSnippet: string,
  isGtm: boolean
): string {
  const code = String(codeSnippet || "").trim()
  if (!code) return code

  if (isGtm) {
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

  const buildFallbackDataLayerSnippet = (): { snippet: string; available: boolean } => {
    const id = String(options.scenarioId || "").toLowerCase()
    const title = String(options.scenarioTitle || "").toLowerCase()
    const cat = String(options.category || "").toLowerCase()
    const it = String(options.interactionType || "").toLowerCase()
    const blob = `${id} ${title} ${cat} ${it}`

    // Prefer a deterministic event name similar to what Define Goals doc generates.
    const eventName = (() => {
      if (blob.includes("form load") || id.includes("form_load") || id.includes("formload")) return "formLoad"
      if (blob.includes("form start") || id.includes("form_start") || id.includes("formstart")) return "formStart"
      if (blob.includes("form complete") || id.includes("form_complete") || id.includes("formcomplete")) return "formComplete"
      if (blob.includes("abandon") || id.includes("abandon")) return "formAbandonment"
      if (blob.includes("validation") || id.includes("validation")) return "formValidationError"
      if (blob.includes("internal campaign") || id.includes("internalcampaign")) return "internalcampaignClick"
      if (blob.includes("search") && blob.includes("with result")) return "searchWithResult"
      if (blob.includes("search") && blob.includes("without result")) return "searchWithoutResult"
      if (blob.includes("search") && blob.includes("result") && blob.includes("click")) return "searchResultClick"
      if (blob.includes("scroll")) return "scrollDepth"
      if (blob.includes("video") && blob.includes("start")) return "videoStart"
      if (blob.includes("video") && (blob.includes("complete") || blob.includes("end"))) return "videoComplete"
      if (blob.includes("hover")) return "hover"
      if (blob.includes("click") || blob.includes("cta") || blob.includes("button") || blob.includes("link")) return "ctaClick"
      return "eventName"
    })()

    // Mirror the Define Goals doc style: nested wrapper objects for common domains.
    const obj: Record<string, any> = { event: eventName }

    const formPayload = {
      name: "<Form Name>",
      category: "<Form Category>",
      applicationStatus: "<Application Status>",
      fieldAbandonment: "<Field Abandonment>",
      validationError: "<Validation Error Name with Field Name>",
    }
    const internalCampaignPayload = {
      category: "<Internal Campaign Category>",
      title: "<Internal Campaign Title>",
      ctatext: "<Internal Campaign CTA Text>",
      slot: "<Internal Campaign Slot>",
    }

    if (eventName.toLowerCase().startsWith("form")) {
      obj.form = formPayload
    } else if (eventName === "internalcampaignClick") {
      obj.internalCampaign = internalCampaignPayload
    } else if (eventName.toLowerCase().startsWith("search")) {
      obj.search = { keyword: "<Search Keyword>" }
    } else if (eventName === "scrollDepth") {
      obj.scroll = { percent: "<Scroll Percent>" }
    } else if (eventName.toLowerCase().startsWith("video")) {
      obj.video = { name: "<Video Name>", action: "<start|complete>", percent: "<Watch Percent>" }
    } else if (eventName === "ctaClick") {
      obj.link_text = options.interactionLabel !== "—" ? options.interactionLabel : "<Interaction Label>"
      obj.link_url = parseHrefFromText(
        options.details || "",
        options.recommendation || "",
        ...(options.evidence || [])
      ) || "<Click URL>"
    }

    const jsonString = JSON.stringify(obj, null, 2)
    const code = `${pushFn}(${jsonString});`
    return {
      snippet: formatTechnicalFixWithDeploymentGuidance(code, options.isGtm),
      available: true,
    }
  }

  if (!metric) {
    return buildFallbackDataLayerSnippet()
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
  const interactionType = deriveInteractionType(
    row.scenario_id,
    row.category,
    row.scenario_title
  )
  let interaction = parseInteractionLabel(
    row.ui_details || row.details,
    row.evidence,
    row.scenario_title
  )
  if (interaction === "—" || !interaction.trim()) {
    interaction =
      String(row.scenario_title || "").trim() ||
      String(row.scenario_id || "").trim() ||
      String(row.category || "").trim() ||
      "Issue"
  }
  const metadata =
    interactionType === "Click" ? buildClickMetadataSummary(row) : "Not Applicable"
  const isGtm =
    auditType === "gtm" ||
    String(row.scenario_id || "").toLowerCase().startsWith("gtm_")
  let technicalFix = ""
  let technicalFixAvailable = false
  if (shouldShowTechnicalFix(row.status)) {
    const metric = findMatchingGoalMetric(goalMetrics, row)
    const built = buildTechnicalFixSnippet(metric, {
      isGtm,
      interactionType,
      scenarioId: row.scenario_id,
      scenarioTitle: row.scenario_title,
      category: row.category,
      interactionLabel: interaction,
      pageUrl,
      details: row.details,
      recommendation: row.recommendation,
      evidence: row.evidence,
    })
    technicalFix = built.snippet
    technicalFixAvailable = built.available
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

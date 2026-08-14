/**
 * Structured audit scenario metadata for Auto Heal.
 * Interaction mappings are loaded from GET /api/heal/interaction-mappings.
 */

import type { GoalMetricSpec } from "@/lib/audit-interaction-utils"
import { collectMetricDataLayerPathRoots } from "@/lib/define-goals-contract"
import {
  PAGELOAD_CANONICAL,
  ensureHealInteractionMappingsLoaded,
  getFormPhaseTriggerTypesMap,
  getInteractionTriggerTypesMap,
  getInteractionTypesRequiringDataLayer,
  getIssueTypeToInteractionMap,
  getLaunchInfrastructureScenarioIds,
  getPathRootsByInteractionMap,
  getScenarioIssueTypesMap,
  normalizeTriggerType,
} from "@/lib/heal-interaction-config"

export type HealScenarioRow = {
  scenario_id?: string
  scenario_title?: string
  category?: string
  row_key?: string
  storage_key?: string
  source_url?: string
  interaction_filter_key?: string | null
  gap_code?: string | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  contract_provenance?: Record<string, unknown> | null
  discovery_id?: string | null
  element_context?: Record<string, unknown> | null
  element_metadata?: Record<string, unknown> | null
  prescriptive_mode?: boolean
  status?: string
}

export { ensureHealInteractionMappingsLoaded, normalizeTriggerType, PAGELOAD_CANONICAL }

export function parseFormTrackingScenario(scenarioId: string): {
  formIndex: number
  phase: string
  phaseKey: string
} | null {
  const sid = String(scenarioId ?? "").trim()
  const prefix = "form_tracking_"
  if (!sid.toLowerCase().startsWith(prefix)) return null

  const remainder = sid.slice(prefix.length)
  const separatorIndex = remainder.indexOf("_")
  if (separatorIndex <= 0) return null

  const indexText = remainder.slice(0, separatorIndex)
  const phase = remainder.slice(separatorIndex + 1)
  if (!/^\d+$/.test(indexText) || !phase) return null

  return {
    formIndex: Number.parseInt(indexText, 10),
    phase,
    phaseKey: phase.toLowerCase().replace(/_/g, ""),
  }
}

const CLICK_FILTER_TOKENS = ["click", "button", "cta", "card", "dropdown", "location"] as const

function interactionFromFilterKey(filterKey: string): string | null {
  if (!filterKey) return null
  if (filterKey.includes("scroll")) return "Scroll"
  if (filterKey.includes("hover")) return "Hover"
  if (filterKey.includes("search")) return "Search"
  if (filterKey.includes("video")) return "Video"
  if (CLICK_FILTER_TOKENS.some((token) => filterKey.includes(token))) return "Click"
  return null
}

function interactionFromCategory(category: string): string | null {
  if (!category) return null
  if (category.includes("form")) return "Form"
  if (category.includes("scroll")) return "Scroll"
  if (category.includes("search")) return "Search"
  if (category.includes("video")) return "Video"
  if (category.includes("hover")) return "Hover"
  if (
    category.includes("interaction") ||
    category.includes("cta") ||
    category.includes("button")
  ) {
    return "Click"
  }
  return null
}

/** Classify heal row interaction from scenario registry and category (no metric-name patterns). */
export function deriveHealInteractionType(row: HealScenarioRow): string {
  const scenarioId = String(row.scenario_id ?? "").trim().toLowerCase()
  const category = String(row.category ?? "").trim().toLowerCase()
  const filterKey = String(row.interaction_filter_key ?? "").trim().toLowerCase()
  const issueTypeToInteraction = getIssueTypeToInteractionMap()

  for (const issueType of scenarioToIssueTypes(scenarioId)) {
    const interaction = issueTypeToInteraction[issueType]
    if (interaction) return interaction
  }

  // CDP rows (e.g. cdp_launch_scroll) carry filter_key even when scenario_id is unmapped.
  const fromFilter = interactionFromFilterKey(filterKey)
  if (fromFilter) return fromFilter

  if (isFormTrackingScenarioId(scenarioId)) return "Form"

  const fromCategory = interactionFromCategory(category)
  if (fromCategory) return fromCategory

  if (getLaunchInfrastructureScenarioIds().has(scenarioId)) return "Page Load"
  return "Page Load"
}

function metricTriggerTypes(metric: GoalMetricSpec): Set<string> {
  if (metric.triggerTypes && metric.triggerTypes.size > 0) {
    return metric.triggerTypes
  }
  return new Set()
}

function metricMatchesFormPhase(metric: GoalMetricSpec, phaseKey: string): boolean {
  const allowed = getFormPhaseTriggerTypesMap()[phaseKey]
  if (!allowed) return true
  const triggers = metricTriggerTypes(metric)
  for (const trigger of allowed) {
    if (triggers.has(trigger)) return true
  }
  return false
}

function pathRootsMatchInteraction(roots: Set<string>, interaction: string): boolean {
  const allowed = getPathRootsByInteractionMap()[interaction]
  if (!allowed) return false
  for (const root of roots) {
    if (allowed.has(root)) return true
  }
  return false
}

function interactionFromPathRoots(roots: Set<string>): string | null {
  const pathRootsByInteraction = getPathRootsByInteractionMap()
  for (const [interaction, allowedRoots] of Object.entries(pathRootsByInteraction)) {
    for (const root of roots) {
      if (allowedRoots.has(root)) return interaction
    }
  }
  return null
}

function interactionFromMetricTriggers(
  triggers: Set<string>,
  hasPageloadTrigger: boolean | undefined
): string {
  if (triggers.has("scroll")) return "Scroll"
  if (triggers.has("focus") || triggers.has("submit")) return "Form"
  if (triggers.has("mouseover") || triggers.has("mouseenter")) return "Hover"
  if (triggers.has("click") && !triggers.has(PAGELOAD_CANONICAL)) return "Click"
  if (triggers.has(PAGELOAD_CANONICAL) || hasPageloadTrigger) return "Page Load"
  return "Page Load"
}

/** Classify a Define Goals metric by data layer path roots, then event triggers. */
export function deriveMetricInteractionType(metric: GoalMetricSpec): string {
  const roots = collectMetricDataLayerPathRoots(metric)
  const fromRoots = interactionFromPathRoots(roots)
  if (fromRoots) return fromRoots
  return interactionFromMetricTriggers(metricTriggerTypes(metric), metric.hasPageloadTrigger)
}

export const CLICK_PROBE_SCENARIO_IDS = new Set([
  "click_to_phone_tracking",
  "click_to_whatsapp_tracking",
  "dropdown_menu_tracking",
  "location_interaction_tracking",
  "click_to_top_tracking",
])

export function isCtaInteractionScenarioId(scenarioId: string): boolean {
  const sid = String(scenarioId ?? "").trim().toLowerCase()
  if (!sid) return false
  if (
    sid === "button_click_tracking" ||
    sid === "button_tracking_summary" ||
    sid === "aep_button_click_tracking" ||
    CLICK_PROBE_SCENARIO_IDS.has(sid)
  ) {
    return true
  }
  return sid.startsWith("cta_interaction_")
}

export const AUTH_HEAL_FILTER_KEYS = new Set([
  "login",
  "signup",
  "password_toggle",
  "otp_verification",
  "forgot_password",
  "social_login",
])

const AUTH_HEAL_SCENARIO_IDS = new Set([
  "login_tracking",
  "signup_tracking",
  "password_toggle_tracking",
  "otp_verification_tracking",
  "forgot_password_tracking",
  "social_login_tracking",
])

function isAuthHealRow(row: HealScenarioRow): boolean {
  const filterKey = String(row.interaction_filter_key ?? "").trim().toLowerCase()
  if (AUTH_HEAL_FILTER_KEYS.has(filterKey)) return true
  const scenarioId = String(row.scenario_id ?? "").trim().toLowerCase()
  if (AUTH_HEAL_SCENARIO_IDS.has(scenarioId)) return true
  return String(row.category ?? "").toLowerCase().includes("authentication")
}

export const INPUT_HEAL_FILTER_KEYS = new Set([
  "text_input",
  "checkbox_selection",
  "radio_button_selection",
  "date_picker",
  "file_upload",
  "otp_input",
])

const INPUT_HEAL_SCENARIO_IDS = new Set([
  "text_input_tracking",
  "checkbox_selection_tracking",
  "radio_button_selection_tracking",
  "date_picker_tracking",
  "file_upload_tracking",
  "otp_input_tracking",
  "input_tracking",
])

function isInputHealRow(row: HealScenarioRow): boolean {
  const filterKey = String(row.interaction_filter_key ?? "").trim().toLowerCase()
  if (INPUT_HEAL_FILTER_KEYS.has(filterKey)) return true
  const scenarioId = String(row.scenario_id ?? "").trim().toLowerCase()
  if (INPUT_HEAL_SCENARIO_IDS.has(scenarioId)) return true
  const category = String(row.category ?? "").toLowerCase()
  return category.includes("input interaction") || category === "input"
}

const PAGE404_SCENARIO_IDS = new Set(["page404_error_tagging", "gtm_error_detection"])
const CTA_CAMPAIGN_PATH_ROOTS = ["internalcampaign", "clickinteraction", "form"] as const
const INPUT_FORM_TRIGGERS = ["change", "focus", "blur", "submit"] as const

function metricHasPageloadTrigger(metric: GoalMetricSpec): boolean {
  return metric.hasPageloadTrigger === true || metricTriggerTypes(metric).has(PAGELOAD_CANONICAL)
}

function rootsBlockPage404Metric(metric: GoalMetricSpec): boolean {
  const roots = collectMetricDataLayerPathRoots(metric)
  return CTA_CAMPAIGN_PATH_ROOTS.some((root) => roots.has(root))
}

function matchesPageloadInfrastructureMetric(
  metric: GoalMetricSpec,
  scenarioId: string
): boolean {
  // 404 infrastructure must not bind to CTA/campaign pageload metrics.
  if (PAGE404_SCENARIO_IDS.has(scenarioId) && rootsBlockPage404Metric(metric)) {
    return false
  }
  return metricHasPageloadTrigger(metric)
}

function matchesAuthHealMetric(
  metricInteraction: string,
  roots: Set<string>,
  triggers: Set<string>
): boolean {
  if (!triggers.has("click")) return false
  return (
    metricInteraction === "Form" ||
    metricInteraction === "Click" ||
    pathRootsMatchInteraction(roots, "Form") ||
    pathRootsMatchInteraction(roots, "Click")
  )
}

function matchesInputHealMetric(
  metricInteraction: string,
  roots: Set<string>,
  triggers: Set<string>
): boolean {
  if (!INPUT_FORM_TRIGGERS.some((trigger) => triggers.has(trigger))) return false
  return metricInteraction === "Form" || pathRootsMatchInteraction(roots, "Form")
}

function matchesInteractionTriggers(
  rowInteraction: string,
  triggers: Set<string>
): boolean {
  const allowedTriggers = getInteractionTriggerTypesMap()[rowInteraction]
  if (!allowedTriggers || allowedTriggers.size === 0) return false
  for (const trigger of allowedTriggers) {
    if (triggers.has(trigger)) return true
  }
  return false
}

/** Match audit heal rows to Define Goals metrics using scenario + trigger metadata. */
export function healRowMatchesMetricSpec(metric: GoalMetricSpec, row: HealScenarioRow): boolean {
  const scenarioId = String(row.scenario_id ?? "").trim().toLowerCase()
  if (!scenarioId) return false

  if (getLaunchInfrastructureScenarioIds().has(scenarioId)) {
    return matchesPageloadInfrastructureMetric(metric, scenarioId)
  }

  if (PAGE404_SCENARIO_IDS.has(scenarioId)) {
    return matchesPageloadInfrastructureMetric(metric, scenarioId)
  }

  if (isFormTrackingScenarioId(scenarioId)) {
    const parsed = parseFormTrackingScenario(scenarioId)
    if (!parsed) return false
    return metricMatchesFormPhase(metric, parsed.phaseKey)
  }

  const rowInteraction = deriveHealInteractionType(row)
  const metricInteraction = deriveMetricInteractionType(metric)
  const roots = collectMetricDataLayerPathRoots(metric)
  const triggers = metricTriggerTypes(metric)

  // Auth family: Authentication→Form rows must also match Launch clickInteraction (Click)
  // and GTM form_id click metrics.
  if (isAuthHealRow(row) && matchesAuthHealMetric(metricInteraction, roots, triggers)) {
    return true
  }

  // Input family: Input→Form rows match Form metrics with change/focus.
  if (isInputHealRow(row) && matchesInputHealMetric(metricInteraction, roots, triggers)) {
    return true
  }

  if (rowInteraction !== metricInteraction) return false
  if (roots.size > 0 && pathRootsMatchInteraction(roots, rowInteraction)) return true
  return matchesInteractionTriggers(rowInteraction, triggers)
}

function healMetricMatchScore(metric: GoalMetricSpec, row: HealScenarioRow): number | null {
  if (!healRowMatchesMetricSpec(metric, row)) return null

  let score = 0
  const rowInteraction = deriveHealInteractionType(row)
  const metricInteraction = deriveMetricInteractionType(metric)

  if (String(metric.eventName ?? "").trim()) {
    score += 10
  }
  if (rowInteraction === metricInteraction) {
    score += 100
  }

  const roots = collectMetricDataLayerPathRoots(metric)
  if (roots.size > 0 && pathRootsMatchInteraction(roots, rowInteraction)) {
    score += 50
  }

  const scenarioId = String(row.scenario_id ?? "").trim().toLowerCase()
  if (getLaunchInfrastructureScenarioIds().has(scenarioId) && rowInteraction === metricInteraction) {
    score += 200
  }

  return score
}

/** True when every heal row has a matching heal-ready metric spec. */
export function healRowsCoveredByMetrics(
  healReadyMetrics: GoalMetricSpec[],
  rows: HealScenarioRow[],
  scenarioIds: string[]
): boolean {
  const healRows = rows.length > 0 ? rows : healRowsFromScenarioIds(scenarioIds)
  if (healRows.length === 0) return false
  return healRows.every((row) => findMatchingGoalMetricForHeal(healReadyMetrics, row) !== null)
}

/** Pick the best Define Goals metric for a heal row using interaction + path-root ranking. */
export function findMatchingGoalMetricForHeal(
  metrics: GoalMetricSpec[],
  row: HealScenarioRow
): GoalMetricSpec | null {
  const ranked = metrics
    .map((metric) => ({
      metric,
      score: healMetricMatchScore(metric, row),
    }))
    .filter((entry): entry is { metric: GoalMetricSpec; score: number } => entry.score !== null)
    .sort((left, right) => {
      if (right.score !== left.score) return right.score - left.score
      return (left.metric.metricId ?? 0) - (right.metric.metricId ?? 0)
    })

  return ranked[0]?.metric ?? null
}

/** Stable metric ids allowed for this heal selection (one best metric per row). */
export function collectAllowedHealMetricIds(
  metrics: GoalMetricSpec[],
  healRows: HealScenarioRow[],
  deployAllGoals = false
): Set<number> {
  const allowed = new Set<number>()
  if (deployAllGoals) {
    for (const metric of metrics) {
      if (metric.metricId !== 0) allowed.add(metric.metricId)
    }
    return allowed
  }

  for (const row of healRows) {
    const matched = findMatchingGoalMetricForHeal(metrics, row)
    if (matched && matched.metricId !== 0) allowed.add(matched.metricId)
  }
  return allowed
}

/** Fallback metric when scenario matching fails but interaction type aligns with a goal. */
export function findGoalMetricByInteractionType(
  metrics: GoalMetricSpec[],
  interactionType: string
): GoalMetricSpec | null {
  const matches = metrics.filter(
    (metric) =>
      deriveMetricInteractionType(metric) === interactionType &&
      String(metric.eventName ?? "").trim()
  )
  return matches[0] ?? null
}

export function isFormTrackingScenarioId(scenarioId: string): boolean {
  const sid = String(scenarioId ?? "").trim().toLowerCase()
  return sid.startsWith("form_tracking_")
}

export function scenarioToIssueTypes(scenarioId: string): string[] {
  const sid = String(scenarioId ?? "").trim().toLowerCase()
  if (!sid) return []
  const mapped = getScenarioIssueTypesMap()[sid]
  if (mapped?.length) return [...mapped]
  if (isFormTrackingScenarioId(sid)) return ["Form"]
  if (isCtaInteractionScenarioId(sid)) return ["Button / CTA"]
  return []
}

export function collectIssueTypesFromHealContext(
  explicitIssueTypes: string[],
  scenarioIds: string[]
): string[] {
  const merged: string[] = []
  for (const issueType of explicitIssueTypes) {
    const trimmed = String(issueType ?? "").trim()
    if (trimmed) merged.push(trimmed)
  }
  for (const scenarioId of scenarioIds) {
    merged.push(...scenarioToIssueTypes(scenarioId))
  }
  return [...new Set(merged)]
}

export function healRowsFromScenarioIds(scenarioIds: string[]): HealScenarioRow[] {
  return scenarioIds
    .map((scenarioId) => String(scenarioId ?? "").trim())
    .filter(Boolean)
    .map((scenario_id) => ({ scenario_id }))
}

/** True when the site must push interaction data layer events (form/click/scroll/etc.). */
export function healSelectionRequiresSiteDataLayerPush(
  rows: HealScenarioRow[],
  scenarioIds: string[]
): boolean {
  const rowSources = rows.length > 0 ? rows : healRowsFromScenarioIds(scenarioIds)

  for (const row of rowSources) {
    const interactionType = deriveHealInteractionType(row)
    if (getInteractionTypesRequiringDataLayer().has(interactionType)) {
      return true
    }
    if (isFormTrackingScenarioId(String(row.scenario_id ?? ""))) {
      return true
    }
  }

  return false
}

/** True when heal deploy needs Define Goals metrics with datalayer contracts (not Launch-only). */
export function healSelectionRequiresDataLayerContract(
  rows: HealScenarioRow[],
  scenarioIds: string[]
): boolean {
  if (healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)) {
    return true
  }

  const rowSources = rows.length > 0 ? rows : healRowsFromScenarioIds(scenarioIds)
  if (rowSources.length === 0) {
    return true
  }

  const scenarioKeys = rowSources
    .map((row) => String(row.scenario_id ?? "").trim().toLowerCase())
    .filter(Boolean)

  if (scenarioKeys.length === 0) {
    return true
  }

  return !scenarioKeys.every((scenarioId) => getLaunchInfrastructureScenarioIds().has(scenarioId))
}

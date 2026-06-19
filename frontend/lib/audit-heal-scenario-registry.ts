/**
 * Structured audit scenario metadata for Auto Heal (mirrors backend adobe_heal_plan.py).
 * Uses scenario_id and interaction classification — not free-text regex matching.
 */

import type { GoalMetricSpec } from "@/lib/audit-interaction-utils"
import { collectMetricDataLayerPathRoots } from "@/lib/define-goals-contract"
import {
  LAUNCH_INFRASTRUCTURE_SCENARIO_IDS,
  SCENARIO_ISSUE_TYPES,
} from "@/lib/audit-heal-scenario-ids"

export type HealScenarioRow = {
  scenario_id?: string
  scenario_title?: string
  category?: string
}

export { LAUNCH_INFRASTRUCTURE_SCENARIO_IDS, SCENARIO_ISSUE_TYPES }

const INTERACTION_TYPES_REQUIRING_DATA_LAYER = new Set([
  "Form",
  "Click",
  "Scroll",
  "Search",
  "Video",
  "Hover",
])

/** Issue-type labels from SCENARIO_ISSUE_TYPES → interaction bucket for heal matching. */
export const ISSUE_TYPE_TO_INTERACTION: Readonly<Record<string, string>> = {
  Form: "Form",
  "Button / CTA": "Click",
  "Scroll depth": "Scroll",
  "Internal search": "Search",
  "Error page": "Page Load",
  "Tag presence": "Page Load",
  "Library validation": "Page Load",
  "Tracking stability": "Page Load",
  "Tag firing behavior": "Page Load",
}

export const FORM_PHASE_TRIGGER_TYPES: Readonly<Record<string, ReadonlySet<string>>> = {
  formstart: new Set(["focus"]),
  formsubmit: new Set(["submit"]),
  fielderror: new Set(["click", "change"]),
  formload: new Set(["pageload", "click"]),
  formabandon: new Set(["click", "blur"]),
}

export const INTERACTION_TRIGGER_TYPES: Readonly<Record<string, ReadonlySet<string>>> = {
  Form: new Set(["focus", "submit", "click", "blur", "change"]),
  Click: new Set(["click"]),
  Scroll: new Set(["scroll", "pageload"]),
  Search: new Set(["click", "submit", "pageload"]),
  Video: new Set(["click", "pageload"]),
  Hover: new Set(["click", "mouseover"]),
  "Page Load": new Set(["pageload"]),
}

function normalizeTriggerType(value: unknown): string {
  return String(value || "Pageload").trim().toLowerCase()
}

export { normalizeTriggerType }

export function parseFormTrackingScenario(scenarioId: string): {
  formIndex: number
  phase: string
  phaseKey: string
} | null {
  const sid = String(scenarioId || "").trim()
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

/** Classify heal row interaction from scenario registry and category (no metric-name patterns). */
export function deriveHealInteractionType(row: HealScenarioRow): string {
  const scenarioId = String(row.scenario_id || "").trim().toLowerCase()
  const category = String(row.category || "").trim().toLowerCase()

  for (const issueType of scenarioToIssueTypes(scenarioId)) {
    const interaction = ISSUE_TYPE_TO_INTERACTION[issueType]
    if (interaction) return interaction
  }

  if (isFormTrackingScenarioId(scenarioId)) return "Form"
  if (category.includes("form")) return "Form"
  if (category.includes("scroll")) return "Scroll"
  if (category.includes("search")) return "Search"
  if (category.includes("video")) return "Video"
  if (category.includes("interaction") || category.includes("cta") || category.includes("button")) {
    return "Click"
  }

  if (LAUNCH_INFRASTRUCTURE_SCENARIO_IDS.has(scenarioId)) return "Page Load"

  return "Page Load"
}

function metricTriggerTypes(metric: GoalMetricSpec): Set<string> {
  if (metric.triggerTypes && metric.triggerTypes.size > 0) {
    return metric.triggerTypes
  }
  return metric.hasPageloadTrigger ? new Set(["pageload"]) : new Set()
}

function metricMatchesFormPhase(metric: GoalMetricSpec, phaseKey: string): boolean {
  const allowed = FORM_PHASE_TRIGGER_TYPES[phaseKey]
  if (!allowed) return true
  const triggers = metricTriggerTypes(metric)
  for (const trigger of allowed) {
    if (triggers.has(trigger)) return true
  }
  return false
}

const PATH_ROOTS_BY_INTERACTION: Readonly<Record<string, ReadonlySet<string>>> = {
  Click: new Set(["internalcampaign"]),
  Form: new Set(["form"]),
  Search: new Set(["searches", "search"]),
  Scroll: new Set(["scroll"]),
  Video: new Set(["video"]),
  "Page Load": new Set(["page"]),
}

function pathRootsMatchInteraction(roots: Set<string>, interaction: string): boolean {
  const allowed = PATH_ROOTS_BY_INTERACTION[interaction]
  if (!allowed) return false
  for (const root of roots) {
    if (allowed.has(root)) return true
  }
  return false
}

/** Classify a Define Goals metric by data layer path roots, then event triggers. */
export function deriveMetricInteractionType(metric: GoalMetricSpec): string {
  const roots = collectMetricDataLayerPathRoots(metric)

  if ([...roots].some((root) => root === "internalcampaign")) return "Click"
  if ([...roots].some((root) => root === "form")) return "Form"
  if ([...roots].some((root) => root === "searches" || root === "search")) return "Search"
  if ([...roots].some((root) => root === "scroll")) return "Scroll"
  if ([...roots].some((root) => root === "video")) return "Video"

  const triggers = metricTriggerTypes(metric)
  if (triggers.has("scroll")) return "Scroll"
  if (triggers.has("focus") || triggers.has("submit")) return "Form"
  if (triggers.has("click") && !triggers.has("pageload")) return "Click"
  if (triggers.has("pageload") || metric.hasPageloadTrigger) return "Page Load"
  return "Page Load"
}

export function isCtaInteractionScenarioId(scenarioId: string): boolean {
  const sid = String(scenarioId || "").trim().toLowerCase()
  if (!sid) return false
  if (
    sid === "button_click_tracking" ||
    sid === "button_tracking_summary" ||
    sid === "aep_button_click_tracking"
  ) {
    return true
  }
  return sid.startsWith("cta_interaction_")
}

/** Match audit heal rows to Define Goals metrics using scenario + trigger metadata. */
export function healRowMatchesMetricSpec(metric: GoalMetricSpec, row: HealScenarioRow): boolean {
  const scenarioId = String(row.scenario_id || "").trim().toLowerCase()
  if (!scenarioId) return false

  if (LAUNCH_INFRASTRUCTURE_SCENARIO_IDS.has(scenarioId)) {
    return metric.hasPageloadTrigger === true || metricTriggerTypes(metric).has("pageload")
  }

  if (isFormTrackingScenarioId(scenarioId)) {
    const parsed = parseFormTrackingScenario(scenarioId)
    if (!parsed) return false
    return metricMatchesFormPhase(metric, parsed.phaseKey)
  }

  const rowInteraction = deriveHealInteractionType(row)
  const metricInteraction = deriveMetricInteractionType(metric)
  if (rowInteraction !== metricInteraction) return false

  const roots = collectMetricDataLayerPathRoots(metric)
  if (roots.size > 0 && pathRootsMatchInteraction(roots, rowInteraction)) {
    return true
  }

  const allowedTriggers = INTERACTION_TRIGGER_TYPES[rowInteraction]
  if (!allowedTriggers || allowedTriggers.size === 0) return false

  const triggers = metricTriggerTypes(metric)
  for (const trigger of allowedTriggers) {
    if (triggers.has(trigger)) return true
  }
  return false
}

/** Pick the best Define Goals metric for a heal row (prefers explicit event names). */
export function findMatchingGoalMetricForHeal(
  metrics: GoalMetricSpec[],
  row: HealScenarioRow
): GoalMetricSpec | null {
  const matches = metrics.filter((metric) => healRowMatchesMetricSpec(metric, row))
  if (matches.length === 0) return null

  const withEventName = matches.filter((metric) => String(metric.eventName || "").trim())
  if (withEventName.length > 0) return withEventName[0] ?? null
  return matches[0] ?? null
}

/** Fallback metric when scenario matching fails but interaction type aligns with a goal. */
export function findGoalMetricByInteractionType(
  metrics: GoalMetricSpec[],
  interactionType: string
): GoalMetricSpec | null {
  const matches = metrics.filter(
    (metric) =>
      deriveMetricInteractionType(metric) === interactionType &&
      String(metric.eventName || "").trim()
  )
  return matches[0] ?? null
}

export function isFormTrackingScenarioId(scenarioId: string): boolean {
  const sid = String(scenarioId || "").trim().toLowerCase()
  return sid.startsWith("form_tracking_")
}

export function scenarioToIssueTypes(scenarioId: string): string[] {
  const sid = String(scenarioId || "").trim().toLowerCase()
  if (!sid) return []
  const mapped = SCENARIO_ISSUE_TYPES[sid]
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
    const trimmed = String(issueType || "").trim()
    if (trimmed) merged.push(trimmed)
  }
  for (const scenarioId of scenarioIds) {
    merged.push(...scenarioToIssueTypes(scenarioId))
  }
  return [...new Set(merged)]
}

export function healRowsFromScenarioIds(scenarioIds: string[]): HealScenarioRow[] {
  return scenarioIds
    .map((scenarioId) => String(scenarioId || "").trim())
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
    if (INTERACTION_TYPES_REQUIRING_DATA_LAYER.has(interactionType)) {
      return true
    }
    if (isFormTrackingScenarioId(String(row.scenario_id || ""))) {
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
    .map((row) => String(row.scenario_id || "").trim().toLowerCase())
    .filter(Boolean)

  if (scenarioKeys.length === 0) {
    return true
  }

  return !scenarioKeys.every((scenarioId) => LAUNCH_INFRASTRUCTURE_SCENARIO_IDS.has(scenarioId))
}

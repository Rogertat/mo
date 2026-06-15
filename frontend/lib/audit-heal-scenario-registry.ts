/**
 * Structured audit scenario metadata for Auto Heal (mirrors backend adobe_heal_plan.py).
 * Uses scenario_id and interaction classification — not free-text regex matching.
 */

import { deriveInteractionType } from "@/lib/audit-interaction-utils"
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

export function healSelectionRequiresDataLayerContract(
  rows: HealScenarioRow[],
  scenarioIds: string[]
): boolean {
  const rowSources = rows.length > 0 ? rows : healRowsFromScenarioIds(scenarioIds)

  for (const row of rowSources) {
    const interactionType = deriveInteractionType(
      row.scenario_id,
      row.category,
      row.scenario_title
    )
    if (INTERACTION_TYPES_REQUIRING_DATA_LAYER.has(interactionType)) {
      return true
    }
    if (isFormTrackingScenarioId(String(row.scenario_id || ""))) {
      return true
    }
  }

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

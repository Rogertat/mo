/**
 * Shared prescriptive tracking contract helpers for heal + technical fix.
 */

import { API_CONFIG } from "@/lib/api-config"
import { extractGoalMetricsFromProject } from "@/lib/define-goals-contract"
import { formatTechnicalFixWithDeploymentGuidance } from "@/lib/audit-interaction-utils"
import type { HealScenarioRow } from "@/lib/audit-heal-scenario-registry"
import type { GoalMetricSpec } from "@/lib/audit-interaction-utils"

export type TrackingContract = {
  discovery_id?: string | null
  interaction_filter_key: string
  platform?: string
  expected_datalayer_push?: Record<string, unknown>
  datalayer_event_name: string
  datalayer_root?: string
  event_trigger_type?: string
  beacon_type?: string | null
  dimension_mappings?: Array<{ name?: string; data_layer_path?: string }>
  required_field_paths?: string[]
  scenario_id?: string | null
  coarse_interaction?: string | null
  issue_types?: string[]
}

export type HealRowWithContract = HealScenarioRow & {
  expected_contract?: TrackingContract | Record<string, unknown> | null
  prescriptive_mode?: boolean
}

export function readExpectedContract(
  row: HealRowWithContract | Record<string, unknown>
): TrackingContract | null {
  const record = row as Record<string, unknown>
  let raw = record.expected_contract
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    const meta = record.element_metadata
    if (meta && typeof meta === "object" && !Array.isArray(meta)) {
      raw = (meta as Record<string, unknown>).expected_contract
    }
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null
  }
  const contract = raw as TrackingContract
  const key = String(contract.interaction_filter_key || "").trim()
  const eventName = String(contract.datalayer_event_name || "").trim()
  if (!key || !eventName) {
    return null
  }
  return contract
}

export function extractContractsFromHealRows(
  rows: HealRowWithContract[]
): TrackingContract[] {
  const contracts: TrackingContract[] = []
  const seen = new Set<string>()
  for (const row of rows) {
    const contract = readExpectedContract(row)
    if (!contract) continue
    const dedupeKey = [
      contract.interaction_filter_key,
      contract.datalayer_event_name,
      ...(contract.required_field_paths || []),
    ].join("|")
    if (seen.has(dedupeKey)) continue
    seen.add(dedupeKey)
    contracts.push(contract)
  }
  return contracts
}

export function contractToSnippet(
  contract: TrackingContract,
  isGtm: boolean
): string {
  const pushFn = isGtm ? "dataLayer.push" : "adobeDataLayer.push"
  const payload =
    contract.expected_datalayer_push &&
    typeof contract.expected_datalayer_push === "object" &&
    Object.keys(contract.expected_datalayer_push).length > 0
      ? contract.expected_datalayer_push
      : { event: contract.datalayer_event_name }
  const jsonString = JSON.stringify(payload, null, 2)
  return `${pushFn}(${jsonString});`
}

export function contractToTechnicalFix(
  contract: TrackingContract,
  isGtm: boolean
): string {
  return formatTechnicalFixWithDeploymentGuidance(contractToSnippet(contract, isGtm), isGtm)
}

export async function generateBlueprintGoalsFromContracts(
  contracts: TrackingContract[]
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (contracts.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const response = await fetch(`${API_CONFIG.BASE_URL}/api/tracking/goals/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contracts, dedupe: true }),
  })

  if (!response.ok) {
    const detail = await response.text().catch(() => "")
    throw new Error(
      detail || `Goal generation failed (${response.status})`
    )
  }

  const payload = (await response.json()) as {
    goals?: unknown[]
    metric_count?: number
  }
  const goals = Array.isArray(payload.goals) ? payload.goals : []
  const metrics = extractGoalMetricsFromProject({ goals })
  return {
    metrics,
    goals,
    metricCount: Number(payload.metric_count ?? metrics.length),
  }
}

export function healRowsHavePrescriptiveContracts(rows: HealRowWithContract[]): boolean {
  return extractContractsFromHealRows(rows).length > 0
}

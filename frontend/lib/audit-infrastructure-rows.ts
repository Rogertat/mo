import type { AuditTableRow } from "@/lib/audit-results-filters"
import {
  areAuditInteractionFiltersLoaded,
  getAuditInteractionFilters,
} from "@/lib/audit-interaction-filter-config"
import { resolveInfrastructureInteractionKeys } from "@/lib/audit-validation-scope"

/** Scenario ids treated as page-load / infrastructure (Module 23). */
const INFRASTRUCTURE_SCENARIO_IDS = new Set([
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

const INFRASTRUCTURE_SCENARIO_PREFIXES = [
  "ga4_",
  "gtm_tag_",
  "gtm_library_",
  "gtm_error_",
]

function infrastructureInteractionKeys(): Set<string> {
  if (!areAuditInteractionFiltersLoaded()) return new Set()
  return new Set(
    resolveInfrastructureInteractionKeys(getAuditInteractionFilters().filterKeys)
  )
}

function scenarioIdLooksInfrastructure(scenarioId: string): boolean {
  const sid = scenarioId.trim().toLowerCase()
  if (!sid) return false
  if (INFRASTRUCTURE_SCENARIO_IDS.has(sid)) return true
  return INFRASTRUCTURE_SCENARIO_PREFIXES.some((prefix) => sid.startsWith(prefix))
}

/** True when a row is infrastructure / page-load and controlled by show_infrastructure_issues. */
export function isInfrastructureAuditRow(row: AuditTableRow): boolean {
  const filterKey = row.interactionFilterKey
  if (filterKey === "infrastructure") return true
  if (filterKey && infrastructureInteractionKeys().has(filterKey)) return true
  if (filterKey) return false
  const scenarioId = String(row.scenario_id || "").trim()
  return scenarioIdLooksInfrastructure(scenarioId)
}

export function applyInfrastructureVisibility(
  rows: AuditTableRow[],
  showInfrastructureIssues: boolean
): AuditTableRow[] {
  if (showInfrastructureIssues) return rows
  return rows.filter((row) => !isInfrastructureAuditRow(row))
}

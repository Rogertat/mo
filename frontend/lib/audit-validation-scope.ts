import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

/** Engine gate id for page-load / infrastructure checks (not an interaction key). */
export const INFRASTRUCTURE_ENGINE_GATE = "infrastructure_audit"

/** Stable infrastructure scope keys (used before interaction filter config loads). */
export const KNOWN_INFRASTRUCTURE_SCOPE_KEYS = new Set(["page_load"])

export function resolveInfrastructureInteractionKeys(
  filterOptions: readonly AuditInteractionFilterKeySpec[]
): string[] {
  return filterOptions
    .filter(
      (item) => item.is_active && item.engine_gate === INFRASTRUCTURE_ENGINE_GATE
    )
    .map((item) => item.key)
}

export function scopeIncludesInfrastructureInteraction(
  interactionScope: readonly string[] | undefined,
  filterOptions: readonly AuditInteractionFilterKeySpec[]
): boolean {
  const scope = interactionScope ?? []
  if (scope.some((key) => KNOWN_INFRASTRUCTURE_SCOPE_KEYS.has(key))) {
    return true
  }
  const infraKeys = new Set(resolveInfrastructureInteractionKeys(filterOptions))
  return scope.some((key) => infraKeys.has(key))
}

export function scopeIsExclusivelyInfrastructure(
  interactionScope: readonly string[] | undefined,
  filterOptions: readonly AuditInteractionFilterKeySpec[] = []
): boolean {
  const scope = (interactionScope ?? [])
    .map((key) => String(key ?? "").trim())
    .filter(Boolean)
  if (!scope.length) return false
  const infraKeys = new Set([
    ...KNOWN_INFRASTRUCTURE_SCOPE_KEYS,
    ...resolveInfrastructureInteractionKeys(filterOptions),
  ])
  return scope.every((key) => infraKeys.has(key))
}

export function groupIncludesInfrastructureInteraction(
  interactions: readonly AuditInteractionFilterKeySpec[]
): boolean {
  return interactions.some(
    (item) => item.is_active && item.engine_gate === INFRASTRUCTURE_ENGINE_GATE
  )
}

/** Infrastructure rows in results when scoped; shown whenever page load is in diagnosis scope. */
export function resolveShowInfrastructureIssues(
  interactionScope: readonly string[] | undefined,
  showPageLoadInfrastructure: boolean,
  filterOptions: readonly AuditInteractionFilterKeySpec[] = []
): boolean {
  if (!scopeIncludesInfrastructureInteraction(interactionScope, filterOptions)) {
    return false
  }
  if (scopeIsExclusivelyInfrastructure(interactionScope, filterOptions)) {
    return true
  }
  if (
    (interactionScope ?? []).some((key) =>
      KNOWN_INFRASTRUCTURE_SCOPE_KEYS.has(String(key ?? "").trim())
    )
  ) {
    return true
  }
  return showPageLoadInfrastructure
}

export type AuditValidationSummary = {
  platformLabel: string
  depthLabel: string
  interactionLabels: string[]
  includesPageLoad: boolean
  showPageLoadInfrastructure: boolean
  validatesPlatform: boolean
  validatesDepth: boolean
}

const PLATFORM_LABELS: Record<string, string> = {
  adobe_launch: "Adobe Launch",
  aep_websdk: "AEP Web SDK",
  gtm: "Google Tag Manager (GTM)",
  launch: "Adobe Launch",
}

export function platformLabelForAuditType(auditType: string): string {
  const key = String(auditType ?? "").trim().toLowerCase()
  return PLATFORM_LABELS[key] ?? auditType ?? "Adobe Launch"
}

export function buildAuditValidationSummary(
  auditType: string,
  interactionScope: readonly string[],
  depthLabel: string,
  filterOptions: readonly AuditInteractionFilterKeySpec[],
  showPageLoadInfrastructure: boolean
): AuditValidationSummary {
  const labelByKey = new Map(filterOptions.map((item) => [item.key, item.label]))
  const interactionLabels = interactionScope.map((key) => labelByKey.get(key) ?? key)
  const includesPageLoad = scopeIncludesInfrastructureInteraction(
    interactionScope,
    filterOptions
  )

  return {
    platformLabel: platformLabelForAuditType(auditType),
    depthLabel,
    interactionLabels,
    includesPageLoad,
    showPageLoadInfrastructure: resolveShowInfrastructureIssues(
      interactionScope,
      showPageLoadInfrastructure,
      filterOptions
    ),
    validatesPlatform: true,
    validatesDepth: true,
  }
}

import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

export const PAGE_LOAD_INTERACTION_KEY = "page_load"

/** Infrastructure rows in results only when Page Load is scoped and the toggle is on. */
export function resolveShowInfrastructureIssues(
  interactionScope: readonly string[] | undefined,
  showPageLoadInfrastructure: boolean
): boolean {
  const scope = interactionScope ?? []
  if (!scope.includes(PAGE_LOAD_INTERACTION_KEY)) return false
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
  const key = String(auditType || "").trim().toLowerCase()
  return PLATFORM_LABELS[key] || auditType || "Adobe Launch"
}

export function buildAuditValidationSummary(
  auditType: string,
  interactionScope: readonly string[],
  depthLabel: string,
  filterOptions: readonly AuditInteractionFilterKeySpec[],
  showPageLoadInfrastructure: boolean
): AuditValidationSummary {
  const labelByKey = new Map(filterOptions.map((item) => [item.key, item.label]))
  const interactionLabels = interactionScope.map((key) => labelByKey.get(key) || key)
  const includesPageLoad = interactionScope.includes(PAGE_LOAD_INTERACTION_KEY)

  return {
    platformLabel: platformLabelForAuditType(auditType),
    depthLabel,
    interactionLabels,
    includesPageLoad,
    showPageLoadInfrastructure: resolveShowInfrastructureIssues(
      interactionScope,
      showPageLoadInfrastructure
    ),
    validatesPlatform: true,
    validatesDepth: true,
  }
}

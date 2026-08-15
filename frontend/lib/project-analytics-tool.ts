import { ProjectsApi } from "@/lib/api/projects-api"
import { asString } from "@/lib/as-string"
import {
  AUDIT_WIZARD_TOOL_CATALOG,
  normalizeWizardToolIds,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"

function wizardToolIdToProjectLabel(id: AuditWizardToolId): string | null {
  const tool = AUDIT_WIZARD_TOOL_CATALOG.find((entry) => entry.id === id)
  return tool?.name?.trim() ?? null
}

/** Map audit wizard tool selection to the project `analyticsTool` string. */
export function wizardToolIdsToProjectAnalyticsTool(
  ids: AuditWizardToolId[]
): string | null {
  const labels: string[] = []
  const seen = new Set<AuditWizardToolId>()

  for (const id of normalizeWizardToolIds(ids)) {
    if (!id || seen.has(id)) continue
    seen.add(id)
    const label = wizardToolIdToProjectLabel(id)
    if (label) labels.push(label)
  }

  if (labels.length === 0) return null
  return labels.join(", ")
}

/** When wizard tool ids are unavailable (e.g. non-admin quick audit). */
export function auditTypeToProjectAnalyticsTool(auditType: string): string | null {
  const normalized = asString(auditType).toLowerCase()
  if (normalized === "gtm") return "GTM & GA4"
  if (normalized === "aep_websdk") return "Adobe Experience Platform Web SDK"
  if (normalized === "launch" || normalized === "adobe_launch") return "Adobe Analytics"
  return null
}

export function resolveProjectAnalyticsToolFromSelection(input: {
  selectedToolIds?: AuditWizardToolId[]
  auditType?: string
}): string | null {
  if (input.selectedToolIds && input.selectedToolIds.length > 0) {
    return wizardToolIdsToProjectAnalyticsTool(input.selectedToolIds)
  }
  if (input.auditType) {
    return auditTypeToProjectAnalyticsTool(input.auditType)
  }
  return null
}

/** Human-readable label for a stored project analytics tool value. */
export function displayAnalyticsToolLabel(toolRaw: unknown): string {
  const tool = asString(toolRaw)
  const lower = tool.toLowerCase()
  if (lower === "adobe experience platform web sdk" || lower.includes("experience platform web sdk")) {
    return "AEP"
  }
  if (lower === "aep web sdk" || lower === "adobe web sdk") return "AEP"
  return tool
}

export async function persistProjectSelectedTool(
  projectId: number,
  analyticsTool: string
): Promise<void> {
  const trimmed = asString(analyticsTool)
  if (!projectId || !trimmed) return
  await ProjectsApi.updateProject(projectId, { analyticsTool: trimmed })
}

export async function persistProjectSelectedToolsFromWizardIds(
  projectId: number,
  selectedToolIds?: AuditWizardToolId[]
): Promise<string | null> {
  const analyticsTool = wizardToolIdsToProjectAnalyticsTool(selectedToolIds ?? [])
  if (!projectId || !analyticsTool) return null
  await persistProjectSelectedTool(projectId, analyticsTool)
  return analyticsTool
}

/** Primary display name for a wizard tool id (audit catalog). */
export function wizardToolIdToDisplayName(id: AuditWizardToolId): string {
  return wizardToolIdToProjectLabel(id) ?? id
}

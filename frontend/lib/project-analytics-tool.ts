import { ProjectsApi } from "@/lib/api/projects-api"
import {
  AUDIT_WIZARD_TOOL_CATALOG,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"

const WIZARD_ID_TO_PROJECT_TOOL: Record<AuditWizardToolId, string> = {
  gtm: "Google Tag Manager",
  ga4: "Google Analytics",
  tealium: "Tealium iQ",
  adobe_analytics: "Adobe Analytics",
  aep_websdk: "Adobe Experience Platform Web SDK",
  segment: "Segment",
  meta_pixel: "Meta Pixel",
}

/** Map audit wizard tool selection to the project `analyticsTool` string. */
export function wizardToolIdsToProjectAnalyticsTool(
  ids: AuditWizardToolId[]
): string | null {
  for (const id of ids) {
    const mapped = WIZARD_ID_TO_PROJECT_TOOL[id]
    if (mapped) return mapped
  }
  return null
}

/** Fallback when wizard tool ids are unavailable (e.g. non-admin quick audit). */
export function auditTypeToProjectAnalyticsTool(auditType: string): string | null {
  const normalized = String(auditType || "").trim().toLowerCase()
  if (normalized === "gtm") return "Google Tag Manager"
  if (normalized === "aep_websdk") return "Adobe Experience Platform Web SDK"
  if (normalized === "launch" || normalized === "adobe_launch") return "Adobe Analytics"
  return null
}

export function resolveProjectAnalyticsToolFromSelection(input: {
  selectedToolIds?: AuditWizardToolId[]
  auditType?: string
}): string | null {
  if (input.selectedToolIds?.length) {
    const fromWizard = wizardToolIdsToProjectAnalyticsTool(input.selectedToolIds)
    if (fromWizard) return fromWizard
  }
  if (input.auditType) {
    return auditTypeToProjectAnalyticsTool(input.auditType)
  }
  return null
}

/** Human-readable label for a stored project analytics tool value. */
export function displayAnalyticsToolLabel(toolRaw: unknown): string {
  const tool = String(toolRaw ?? "").trim()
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
  const trimmed = String(analyticsTool || "").trim()
  if (!projectId || !trimmed) return
  await ProjectsApi.updateProject(projectId, { analyticsTool: trimmed })
}

/** Primary display name for a wizard tool id (audit catalog). */
export function wizardToolIdToDisplayName(id: AuditWizardToolId): string {
  return AUDIT_WIZARD_TOOL_CATALOG.find((t) => t.id === id)?.name ?? id
}

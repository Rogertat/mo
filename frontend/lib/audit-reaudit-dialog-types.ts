import type { AuditType } from "@/lib/audit-api"

const DETECTED_AUDIT_TYPES_STORAGE_KEY = "detected_audit_types_by_project"

export function readDetectedAuditTypesFromScanResults(projectId?: number): AuditType[] {
  if (!projectId) return []
  try {
    const raw = localStorage.getItem(DETECTED_AUDIT_TYPES_STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : {}
    const values = Array.isArray(parsed?.[String(projectId)]) ? parsed[String(projectId)] : []
    return values
      .map((v: unknown) => String(v || "").trim().toLowerCase())
      .filter((v: string) => ["adobe_launch", "aep_websdk", "gtm"].includes(v)) as AuditType[]
  } catch {
    return []
  }
}

export function inferAuditTypeFromProjectTool(project: { project_analytics_tool?: string }): AuditType {
  const tool = String(project?.project_analytics_tool || "").trim().toLowerCase()
  if (tool.includes("google tag manager") || tool === "gtm") return "gtm"
  if (tool.includes("web sdk") || tool.includes("aep")) return "aep_websdk"
  return "adobe_launch"
}

export function inferAllowedAuditTypesFromProjectTool(toolRaw: unknown): AuditType[] {
  const tool = String(toolRaw || "").trim().toLowerCase()
  const types: AuditType[] = []
  if (tool.includes("google tag manager") || tool.includes("gtm")) types.push("gtm")
  if (tool.includes("web sdk") || tool.includes("aep")) types.push("aep_websdk")
  if (tool.includes("adobe launch") || tool.includes("launch") || tool.includes("adobe analytics")) {
    types.push("adobe_launch")
  }
  return Array.from(new Set(types))
}

/**
 * Default audit type + allowed types for Select Audit Depth when there is no prior audit session
 * (or whenever scan localStorage / project tool should drive the dialog).
 */
export function resolveReAuditDialogTypesFromProject(project: {
  id?: number
  project_analytics_tool?: string
}): { alignedReAuditType: AuditType; resolvedAllowedTypes: AuditType[] } {
  const inferred = inferAuditTypeFromProjectTool(project)
  const fallbackAllowed = inferAllowedAuditTypesFromProjectTool(project?.project_analytics_tool)
  const scanDetected = readDetectedAuditTypesFromScanResults(project?.id)
  const resolvedAllowedTypes =
    scanDetected.length > 0
      ? scanDetected
      : fallbackAllowed.length > 0
        ? fallbackAllowed
        : [inferred]
  const alignedReAuditType = resolvedAllowedTypes.includes(inferred)
    ? inferred
    : (resolvedAllowedTypes[0] || inferred)
  return { alignedReAuditType, resolvedAllowedTypes }
}

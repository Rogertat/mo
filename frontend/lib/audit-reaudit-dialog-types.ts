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

/** Maps Johari / dialog audit types to values used by audit schedule API (`audit_type`). */
const SCHEDULE_VALUE_BY_AUDIT_TYPE: Record<AuditType, string> = {
  adobe_launch: "launch",
  aep_websdk: "aep_websdk",
  gtm: "gtm",
}

const SCHEDULE_LABEL_BY_AUDIT_TYPE: Record<AuditType, string> = {
  adobe_launch: "Launch",
  aep_websdk: "AEP Web SDK",
  gtm: "GTM",
}

const AUDIT_TYPE_SCHEDULE_ORDER: AuditType[] = ["adobe_launch", "aep_websdk", "gtm"]

/** Stable-order options for `<select>` when only a subset of platforms applies. */
export function scheduleAuditTypeSelectOptions(allowed: AuditType[]): { value: string; label: string }[] {
  const set = new Set(allowed)
  return AUDIT_TYPE_SCHEDULE_ORDER.filter((t) => set.has(t)).map((t) => ({
    value: SCHEDULE_VALUE_BY_AUDIT_TYPE[t],
    label: SCHEDULE_LABEL_BY_AUDIT_TYPE[t],
  }))
}

import type { AuditType } from "@/lib/audit-api"
import { asString } from "@/lib/as-string"

const DETECTED_AUDIT_TYPES_STORAGE_KEY = "detected_audit_types_by_project"

const AUDIT_TYPE_ORDER: AuditType[] = ["adobe_launch", "aep_websdk", "gtm"]

export function readDetectedAuditTypesFromScanResults(projectId?: number): AuditType[] {
  if (!projectId) return []
  try {
    const raw = localStorage.getItem(DETECTED_AUDIT_TYPES_STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : {}
    const values = Array.isArray(parsed?.[asString(projectId)]) ? parsed[asString(projectId)] : []
    return values
      .map((v: unknown) => asString(v).toLowerCase())
      .filter((v: string) => ["adobe_launch", "aep_websdk", "gtm"].includes(v)) as AuditType[]
  } catch {
    return []
  }
}

export function inferAuditTypeFromProjectTool(project: { project_analytics_tool?: string }): AuditType {
  const tool = asString(project?.project_analytics_tool).toLowerCase()
  if (tool.includes("google tag manager") || tool === "gtm") return "gtm"
  if (tool.includes("web sdk") || tool.includes("aep")) return "aep_websdk"
  return "adobe_launch"
}

export function inferAllowedAuditTypesFromProjectTool(toolRaw: unknown): AuditType[] {
  const tool = asString(toolRaw).toLowerCase()
  if (!tool) return []
  const types: AuditType[] = []
  if (tool.includes("google tag manager") || tool.includes("gtm")) types.push("gtm")
  if (tool.includes("web sdk") || tool.includes("aep")) types.push("aep_websdk")
  if (tool.includes("adobe launch") || tool.includes("launch") || tool.includes("adobe analytics")) {
    types.push("adobe_launch")
  }
  return Array.from(new Set(types))
}

/** Normalize audit_type / analytics_tool values from API rows into dialog audit types. */
export function normalizeAuditTypeValue(value: unknown): AuditType | null {
  const raw = asString(value).toLowerCase()
  if (!raw) return null
  if (raw === "launch" || raw === "adobe_launch") return "adobe_launch"
  if (raw === "gtm") return "gtm"
  if (raw === "aep_websdk" || raw === "aep") return "aep_websdk"
  const inferred = inferAllowedAuditTypesFromProjectTool(raw)
  return inferred[0] ?? null
}

type TechnicalDetailsForAuditType = {
  audit_type?: unknown
  platforms?: unknown
  tag_scan_status?: unknown
  tag_scan?: {
    tag_scan_status?: unknown
    mapping?: { platform?: unknown }
    parse?: Record<string, unknown>
  }
}

/**
 * Resolve UI audit type from technical_details (and optional URL/session hint).
 * Prefer explicit audit_type; fall back to Tag Scan status/mapping so GTM runs
 * never render as Adobe Launch when audit_type was not stamped.
 */
export function resolveAuditTypeFromTechnicalDetails(
  technicalDetails?: TechnicalDetailsForAuditType | null,
  fallback?: unknown
): AuditType | null {
  const tech = technicalDetails && typeof technicalDetails === "object" ? technicalDetails : null
  const fromExplicit = normalizeAuditTypeValue(tech?.audit_type)
  if (fromExplicit) return fromExplicit

  const platforms = tech?.platforms
  if (Array.isArray(platforms)) {
    for (const item of platforms) {
      const fromPlatform = normalizeAuditTypeValue(item)
      if (fromPlatform) return fromPlatform
    }
  }

  const mappingPlatform = normalizeAuditTypeValue(tech?.tag_scan?.mapping?.platform)
  if (mappingPlatform) return mappingPlatform

  const parse = tech?.tag_scan?.parse
  if (parse && typeof parse === "object") {
    if (parse.gtm) return "gtm"
    if (parse.aep || parse.aep_websdk) return "aep_websdk"
    if (parse.adobe_launch || parse.launch) return "adobe_launch"
  }

  const status = asString(tech?.tag_scan_status ?? tech?.tag_scan?.tag_scan_status).toLowerCase()
  if (status.startsWith("gtm_")) return "gtm"
  if (status.startsWith("aep_")) return "aep_websdk"
  if (status.startsWith("launch_")) return "adobe_launch"

  return normalizeAuditTypeValue(fallback)
}

export function mergeAllowedAuditTypes(...sources: AuditType[][]): AuditType[] {
  const set = new Set<AuditType>()
  sources.flat().forEach((t) => {
    if (t) set.add(t)
  })
  return AUDIT_TYPE_ORDER.filter((t) => set.has(t))
}

/** Collect platforms from prior audit runs (technical_details.audit_type, analytics_tool, etc.). */
export function collectAuditTypesFromAuditHistory(audits: unknown[]): AuditType[] {
  const types: AuditType[] = []
  for (const row of audits) {
    const audit = row as {
      technical_details?: { audit_type?: string }
      audit_type?: string
      analytics_tool?: string
      selected_tool?: string
      tool?: string
    }
    const fromType = normalizeAuditTypeValue(
      audit?.technical_details?.audit_type ?? audit?.audit_type
    )
    if (fromType) types.push(fromType)
    types.push(
      ...inferAllowedAuditTypesFromProjectTool(
        audit?.analytics_tool ?? audit?.selected_tool ?? audit?.tool
      )
    )
  }
  return mergeAllowedAuditTypes(types)
}

export type ReAuditProjectContext = {
  id?: number
  project_analytics_tool?: string
  project_detected_tools?: string
  /** Row or session the user clicked — pre-selects platform when valid. */
  preferredAuditType?: AuditType
  /** Platforms already used in completed audits for this project. */
  priorAuditTypes?: AuditType[]
}

/**
 * Default audit type + allowed types for Select Audit Depth / URL list dialogs.
 * Unions smart-scan storage, detected tools, project tool, and prior audit history.
 */
export function resolveReAuditDialogTypesFromProject(
  project: ReAuditProjectContext
): { alignedReAuditType: AuditType; resolvedAllowedTypes: AuditType[] } {
  const inferred = inferAuditTypeFromProjectTool(project)
  const scanDetected = readDetectedAuditTypesFromScanResults(project?.id)
  const fromDetectedTools = inferAllowedAuditTypesFromProjectTool(project?.project_detected_tools)
  const fromAnalyticsTool = inferAllowedAuditTypesFromProjectTool(project?.project_analytics_tool)
  const fromHistory = project?.priorAuditTypes ?? []

  const resolvedAllowedTypes = mergeAllowedAuditTypes(
    scanDetected,
    fromDetectedTools,
    fromAnalyticsTool,
    fromHistory
  )

  const allowed =
    resolvedAllowedTypes.length > 0 ? resolvedAllowedTypes : [inferred]

  const preferred = project?.preferredAuditType
  let alignedReAuditType: AuditType
  if (preferred && allowed.includes(preferred)) {
    alignedReAuditType = preferred
  } else if (allowed.includes(inferred)) {
    alignedReAuditType = inferred
  } else {
    alignedReAuditType = allowed[0] ?? inferred
  }

  return { alignedReAuditType, resolvedAllowedTypes: allowed }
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

/** Stable-order options for `<select>` when only a subset of platforms applies. */
export function scheduleAuditTypeSelectOptions(allowed: AuditType[]): { value: string; label: string }[] {
  const set = new Set(allowed)
  return AUDIT_TYPE_ORDER.filter((t) => set.has(t)).map((t) => ({
    value: SCHEDULE_VALUE_BY_AUDIT_TYPE[t],
    label: SCHEDULE_LABEL_BY_AUDIT_TYPE[t],
  }))
}

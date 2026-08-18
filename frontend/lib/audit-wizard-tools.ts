import type { AuditType } from "@/lib/audit-api"
import { inferAllowedAuditTypesFromProjectTool } from "@/lib/audit-reaudit-dialog-types"

export type AuditWizardToolId =
  | "gtm"
  | "ga4"
  | "tealium"
  | "adobe_analytics"
  | "aep_websdk"
  | "segment"
  | "meta_pixel"

export type AuditWizardToolDefinition = {
  id: AuditWizardToolId
  name: string
  description: string
  /** Maps to backend audit_type when this tool is selected. */
  auditType?: AuditType
  iconLabel: string
  iconClassName: string
}

/** GTM and GA4 share one audit engine; ga4 remains a legacy id for stored selections. */
export const GTM_GA4_WIZARD_TOOL_ID: AuditWizardToolId = "gtm"

/** Tools that map to a runnable audit engine (shown in the diagnose wizard). */
export const AUDITABLE_WIZARD_TOOLS: AuditWizardToolDefinition[] = [
  {
    id: "gtm",
    name: "GTM & GA4",
    description: "Tag container, triggers & event validation",
    auditType: "gtm",
    iconLabel: "GTM",
    iconClassName: "bg-[#4285F4] text-white",
  },
  {
    id: "adobe_analytics",
    name: "Adobe Analytics",
    description: "Launch & implementation audit",
    auditType: "adobe_launch",
    iconLabel: "Aa",
    iconClassName: "bg-[#EB1000] text-white",
  },
  {
    id: "aep_websdk",
    name: "AEP Web SDK",
    description: "Experience Platform Web SDK",
    auditType: "aep_websdk",
    iconLabel: "AEP",
    iconClassName: "bg-[#1473E6] text-white",
  },
]

export const AUDIT_WIZARD_TOOL_CATALOG: AuditWizardToolDefinition[] = [
  {
    id: "gtm",
    name: "GTM & GA4",
    description: "Tag container, triggers & event validation",
    auditType: "gtm",
    iconLabel: "GTM",
    iconClassName: "bg-[#4285F4] text-white",
  },
  {
    id: "tealium",
    name: "Tealium iQ",
    description: "Tag management platform",
    iconLabel: "T",
    iconClassName: "bg-[#0EBAC5] text-white",
  },
  {
    id: "adobe_analytics",
    name: "Adobe Analytics",
    description: "Launch & implementation audit",
    auditType: "adobe_launch",
    iconLabel: "Aa",
    iconClassName: "bg-[#EB1000] text-white",
  },
  {
    id: "aep_websdk",
    name: "AEP Web SDK",
    description: "Experience Platform Web SDK",
    auditType: "aep_websdk",
    iconLabel: "AEP",
    iconClassName: "bg-[#1473E6] text-white",
  },
  {
    id: "segment",
    name: "Segment",
    description: "Customer data platform",
    iconLabel: "S",
    iconClassName: "bg-[#52BD95] text-white",
  },
  {
    id: "meta_pixel",
    name: "Meta Pixel",
    description: "Facebook conversion tracking",
    iconLabel: "f",
    iconClassName: "bg-[#1877F2] text-white",
  },
]

const DETECTED_TOOL_ALIASES: Record<AuditWizardToolId, string[]> = {
  gtm: ["gtm", "google tag manager", "googletagmanager"],
  ga4: ["ga4", "google analytics", "google analytics 4", "gtag", "ga "],
  tealium: ["tealium", "tealium iq", "utag"],
  adobe_analytics: ["adobe analytics", "adobe launch", "launch", "satellite"],
  aep_websdk: [
    "aep",
    "web sdk",
    "websdk",
    "alloy",
    "adobe experience platform",
    "experience platform web sdk",
  ],
  segment: ["segment", "analytics.js"],
  meta_pixel: ["meta pixel", "facebook pixel", "fbq", "meta"],
}

function textMentionsTool(text: string, toolId: AuditWizardToolId): boolean {
  const hay = text.toLowerCase()
  return DETECTED_TOOL_ALIASES[toolId].some((alias) => hay.includes(alias))
}

function mentionsGtmOrGa4(text: string): boolean {
  return textMentionsTool(text, "gtm") || textMentionsTool(text, "ga4")
}

/** Collapse legacy ga4 selections into the single GTM & GA4 card. */
export function normalizeWizardToolIds(ids: AuditWizardToolId[]): AuditWizardToolId[] {
  const out: AuditWizardToolId[] = []
  const seen = new Set<AuditWizardToolId>()

  for (const id of ids) {
    const normalized = id === "ga4" ? GTM_GA4_WIZARD_TOOL_ID : id
    if (!seen.has(normalized)) {
      seen.add(normalized)
      out.push(normalized)
    }
  }

  return out
}

export function resolveAuditWizardDetectedToolIds(input: {
  allowedAuditTypes?: AuditType[]
  detectedToolsRaw?: string
  projectAnalyticsTool?: string
}): Set<AuditWizardToolId> {
  const detected = new Set<AuditWizardToolId>()
  const combined = [
    input.detectedToolsRaw,
    input.projectAnalyticsTool,
  ]
    .filter(Boolean)
    .join(" | ")

  if (combined.trim()) {
    for (const tool of AUDIT_WIZARD_TOOL_CATALOG) {
      if (tool.id === GTM_GA4_WIZARD_TOOL_ID) {
        if (mentionsGtmOrGa4(combined)) detected.add(GTM_GA4_WIZARD_TOOL_ID)
        continue
      }
      if (textMentionsTool(combined, tool.id)) {
        detected.add(tool.id)
      }
    }
  }

  const inferred = inferAllowedAuditTypesFromProjectTool(combined)
  if (inferred.includes("gtm")) {
    detected.add(GTM_GA4_WIZARD_TOOL_ID)
  }
  if (inferred.includes("adobe_launch")) detected.add("adobe_analytics")
  if (inferred.includes("aep_websdk")) detected.add("aep_websdk")

  // Availability is not detection evidence. Only filter inferred/project-tool
  // signals — never hide platforms explicitly reported by a quick scan string.
  const hasScanDetectionSignal = Boolean(input.detectedToolsRaw?.trim())
  if (input.allowedAuditTypes?.length && !hasScanDetectionSignal) {
    const allowedIds = new Set<AuditWizardToolId>()
    if (input.allowedAuditTypes.includes("gtm")) allowedIds.add(GTM_GA4_WIZARD_TOOL_ID)
    if (input.allowedAuditTypes.includes("adobe_launch")) allowedIds.add("adobe_analytics")
    if (input.allowedAuditTypes.includes("aep_websdk")) allowedIds.add("aep_websdk")
    for (const id of detected) {
      if (!allowedIds.has(id)) detected.delete(id)
    }
  }

  return detected
}

export function mapWizardToolSelectionToAuditType(
  selectedToolIds: AuditWizardToolId[],
  fallback: AuditType = "adobe_launch"
): AuditType {
  const types = mapWizardToolSelectionToAuditTypes(selectedToolIds, fallback)
  return types[0] ?? fallback
}

export function mapWizardToolSelectionToAuditTypes(
  selectedToolIds: AuditWizardToolId[],
  fallback: AuditType = "adobe_launch"
): AuditType[] {
  const types: AuditType[] = []
  const seen = new Set<AuditType>()
  for (const id of normalizeWizardToolIds(selectedToolIds)) {
    const tool = AUDIT_WIZARD_TOOL_CATALOG.find((t) => t.id === id)
    if (tool?.auditType && !seen.has(tool.auditType)) {
      seen.add(tool.auditType)
      types.push(tool.auditType)
    }
  }
  return types.length > 0 ? types : [fallback]
}

export function defaultToolSelectionFromDetected(
  detected: Set<AuditWizardToolId>,
  maxSelections = 3
): AuditWizardToolId[] {
  const auditable = AUDIT_WIZARD_TOOL_CATALOG.filter(
    (tool) => tool.auditType && detected.has(tool.id)
  )
  return normalizeWizardToolIds(auditable.map((tool) => tool.id)).slice(0, maxSelections)
}

export function formatDiagnosingDomain(baseUrl?: string, projectName?: string): string | undefined {
  const raw = (baseUrl ?? projectName ?? "").trim()
  if (!raw) return undefined
  try {
    const withProtocol = raw.includes("://") ? raw : `https://${raw}`
    const host = new URL(withProtocol).hostname.replace(/^www\./, "")
    return host || raw
  } catch {
    return raw.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0]
  }
}

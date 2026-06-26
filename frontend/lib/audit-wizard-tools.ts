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

export const AUDIT_WIZARD_TOOL_CATALOG: AuditWizardToolDefinition[] = [
  {
    id: "gtm",
    name: "Google Tag Manager",
    description: "Tag & trigger container",
    auditType: "gtm",
    iconLabel: "GTM",
    iconClassName: "bg-[#4285F4] text-white",
  },
  {
    id: "ga4",
    name: "Google Analytics 4",
    description: "Event & property validation",
    auditType: "gtm",
    iconLabel: "GA4",
    iconClassName: "bg-[#E37400] text-white",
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
  aep_websdk: ["aep", "web sdk", "websdk", "alloy"],
  segment: ["segment", "analytics.js"],
  meta_pixel: ["meta pixel", "facebook pixel", "fbq", "meta"],
}

function textMentionsTool(text: string, toolId: AuditWizardToolId): boolean {
  const hay = text.toLowerCase()
  return DETECTED_TOOL_ALIASES[toolId].some((alias) => hay.includes(alias))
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
      if (textMentionsTool(combined, tool.id)) {
        detected.add(tool.id)
      }
    }
  }

  const fromAllowed = input.allowedAuditTypes ?? []
  if (fromAllowed.includes("gtm")) {
    detected.add("gtm")
    detected.add("ga4")
  }
  if (fromAllowed.includes("adobe_launch")) detected.add("adobe_analytics")
  if (fromAllowed.includes("aep_websdk")) detected.add("aep_websdk")

  const inferred = inferAllowedAuditTypesFromProjectTool(combined)
  if (inferred.includes("gtm")) {
    detected.add("gtm")
    detected.add("ga4")
  }
  if (inferred.includes("adobe_launch")) detected.add("adobe_analytics")
  if (inferred.includes("aep_websdk")) detected.add("aep_websdk")

  return detected
}

export function mapWizardToolSelectionToAuditType(
  selectedToolIds: AuditWizardToolId[],
  fallback: AuditType = "adobe_launch"
): AuditType {
  for (const id of selectedToolIds) {
    const tool = AUDIT_WIZARD_TOOL_CATALOG.find((t) => t.id === id)
    if (tool?.auditType) return tool.auditType
  }
  return fallback
}

export function formatDiagnosingDomain(baseUrl?: string, projectName?: string): string | undefined {
  const raw = (baseUrl || projectName || "").trim()
  if (!raw) return undefined
  try {
    const withProtocol = raw.includes("://") ? raw : `https://${raw}`
    const host = new URL(withProtocol).hostname.replace(/^www\./, "")
    return host || raw
  } catch {
    return raw.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0]
  }
}

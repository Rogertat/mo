import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

export type DiagnosisCapabilitiesResponse = {
  audit_type: string
  filter_keys: Array<
    AuditInteractionFilterKeySpec & {
      supported?: boolean
      diagnosis_supported?: boolean
      heal_supported?: boolean
      notes?: string
    }
  >
  supported_interaction_keys: string[]
  heal_supported_interaction_keys?: string[]
  taxonomy?: Array<{
    category_key: string
    category_label: string
    sort_order: number
    interactions: Array<{
      key: string
      label: string
      engine_gate?: string | null
      execution_profile?: string | null
      is_active: boolean
      sort_order: number
      supported?: boolean
      diagnosis_supported?: boolean
      heal_supported?: boolean
      notes?: string
    }>
  }>
}

/** Maps UI audit types (adobe_launch) to backend capability keys (launch). */
export function toDiagnosisCapabilitiesAuditType(auditType: string): string {
  const raw = auditType.trim().toLowerCase()
  if (raw === "adobe_launch" || raw === "launch") return "launch"
  if (raw === "aep" || raw === "aep_websdk") return "aep_websdk"
  if (raw === "gtm") return "gtm"
  return raw
}

export async function fetchDiagnosisCapabilities(
  auditType: string
): Promise<DiagnosisCapabilitiesResponse> {
  const { API_CONFIG } = await import("@/lib/api-config")
  const params = new URLSearchParams({
    audit_type: toDiagnosisCapabilitiesAuditType(auditType),
  })
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/diagnosis/capabilities?${params.toString()}`,
    { method: "GET", credentials: "include" }
  )
  if (!response.ok) {
    throw new Error(`Failed to load diagnosis capabilities (${response.status})`)
  }
  return (await response.json()) as DiagnosisCapabilitiesResponse
}

export function applyCapabilitySupport(
  keys: AuditInteractionFilterKeySpec[],
  supportedKeys: readonly string[] | undefined
): AuditInteractionFilterKeySpec[] {
  if (!supportedKeys?.length) return keys
  const allowed = new Set(supportedKeys)
  return keys.filter((item) => allowed.has(item.key))
}

/** Keep only keys the backend accepts for the given audit type. */
export function filterSupportedInteractionScope(
  scope: readonly string[],
  supportedKeys: readonly string[] | undefined
): string[] {
  if (!scope.length) return []
  if (!supportedKeys?.length) return [...scope]
  const allowed = new Set(supportedKeys)
  return scope.filter((key) => allowed.has(key))
}

/** Filter keys by diagnosis support (falls back to legacy `supported` list). */
export function applyDiagnosisCapabilitySupport(
  keys: AuditInteractionFilterKeySpec[],
  caps: Pick<DiagnosisCapabilitiesResponse, "filter_keys" | "supported_interaction_keys">
): AuditInteractionFilterKeySpec[] {
  const diagnosisKeys = caps.filter_keys
    ?.filter((row) => row.diagnosis_supported ?? row.supported)
    .map((row) => row.key)
  if (diagnosisKeys?.length) {
    return applyCapabilitySupport(keys, diagnosisKeys)
  }
  return applyCapabilitySupport(keys, caps.supported_interaction_keys)
}

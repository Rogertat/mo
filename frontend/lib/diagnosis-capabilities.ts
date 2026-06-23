import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

export type DiagnosisCapabilitiesResponse = {
  audit_type: string
  filter_keys: Array<
    AuditInteractionFilterKeySpec & {
      supported?: boolean
    }
  >
  supported_interaction_keys: string[]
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
    }>
  }>
}

export async function fetchDiagnosisCapabilities(
  auditType: string
): Promise<DiagnosisCapabilitiesResponse> {
  const { API_CONFIG } = await import("@/lib/api-config")
  const params = new URLSearchParams({ audit_type: auditType })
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

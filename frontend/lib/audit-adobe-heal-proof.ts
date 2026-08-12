import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"
import type { HealVerificationResult, HealVerificationStatus } from "@/lib/audit-heal-records"
import type { HealBeforeSnapshot } from "@/lib/audit-adobe-heal-verify"

export type AnalyticsProofLayers = {
  data_layer_runtime?: boolean
  network_beacon?: boolean
  payload_mapping?: boolean
  data_layer_correlation?: boolean
}

export type RuntimeProofRowResult = {
  storage_key?: string
  scenario_id?: string
  source_url?: string
  layers?: AnalyticsProofLayers
  proof_status?: HealVerificationStatus
  errors?: string[]
  beacon_urls?: string[]
  data_layer_pushes?: Array<Record<string, unknown>>
}

export type RuntimeProofResponse = {
  skipped?: boolean
  reason?: string
  verification_status?: string
  row_results?: Record<string, RuntimeProofRowResult>
}

export function buildHealRowsForRuntimeProof(
  beforeSnapshots: Record<string, HealBeforeSnapshot>
): Array<{
  storage_key: string
  source_url: string
  scenario_id: string
  category?: string
}> {
  return Object.entries(beforeSnapshots).map(([storageKey, snapshot]) => ({
    storage_key: storageKey,
    source_url: String(snapshot.url ?? "").trim(),
    scenario_id: String(snapshot.scenarioId ?? "").trim(),
    category: snapshot.category,
  }))
}

export function combineVerificationWithProofStatus(
  auditStatus: HealVerificationStatus,
  proofStatus: HealVerificationStatus,
  proofLayers?: AnalyticsProofLayers
): HealVerificationStatus {
  const rank: Record<HealVerificationStatus, number> = {
    published_unverified: -2,
    verifying: -1,
    pending: -1,
    inconclusive: 0,
    failed: 0,
    partial: 1,
    verified: 2,
  }
  const audit = auditStatus in rank ? auditStatus : "partial"
  const proof = proofStatus in rank ? proofStatus : "failed"

  // Re-audit PASS is authoritative when Adobe beacons fired but the site has no data layer.
  if (
    audit === "verified" &&
    proof === "partial" &&
    proofLayers?.network_beacon &&
    proofLayers?.data_layer_runtime !== true
  ) {
    return "verified"
  }

  if (rank[proof] < rank[audit]) {
    return proof
  }
  if (proof === "verified" && audit === "verified") {
    return "verified"
  }
  if (proof === "partial" || audit === "partial") {
    return "partial"
  }
  return audit
}

export function mergeAnalyticsProofIntoVerificationResults(
  auditResults: Record<string, HealVerificationResult>,
  proofByKey: Record<string, RuntimeProofRowResult>
): Record<string, HealVerificationResult> {
  const merged: Record<string, HealVerificationResult> = { ...auditResults }

  Object.entries(auditResults).forEach(([storageKey, result]) => {
    const proof = proofByKey[storageKey]
    if (!proof) return

    const proofStatus = proof.proof_status ?? "failed"
    merged[storageKey] = {
      ...result,
      verificationStatus: combineVerificationWithProofStatus(
        result.verificationStatus,
        proofStatus,
        proof.layers
      ),
      analyticsProof: proof.layers,
      proofErrors: proof.errors,
    }
  })

  return merged
}

export async function runAdobeHealRuntimeProof(input: {
  projectId: number
  projectData: Record<string, unknown>
  healRows: Array<Record<string, unknown>>
  libraryBuildSkipped?: boolean
  rowKeys?: string[]
  healUrl?: string
  originalAuditId?: number
  configId?: number
  implementationId?: string
  signal?: AbortSignal
}): Promise<RuntimeProofResponse> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/adobe/heal/runtime-proof`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: input.projectId,
      project_data: input.projectData,
      heal_rows: input.healRows,
      library_build_skipped: Boolean(input.libraryBuildSkipped),
      row_keys: input.rowKeys ?? [],
      heal_url: input.healUrl,
      original_audit_id: input.originalAuditId,
      config_id: input.configId,
      implementation_id: input.implementationId,
    }),
    signal: input.signal,
  })

  const data = (await response.json().catch(() => ({}))) as RuntimeProofResponse & {
    detail?: string
    verification_status?: string
  }
  if (!response.ok) {
    throw new Error(data.detail ?? `Runtime heal proof failed: ${response.status}`)
  }
  return data
}

export function downgradeVerifiedWithoutProof(
  auditResults: Record<string, HealVerificationResult>,
  reason: string
): Record<string, HealVerificationResult> {
  const merged: Record<string, HealVerificationResult> = { ...auditResults }
  Object.entries(auditResults).forEach(([key, result]) => {
    if (result.verificationStatus !== "verified") return
    merged[key] = {
      ...result,
      verificationStatus: "partial",
      proofErrors: [...(result.proofErrors ?? []), reason],
    }
  })
  return merged
}

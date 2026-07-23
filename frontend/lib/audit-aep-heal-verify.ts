/**
 * AEP Web SDK post-heal verification — mirrors Adobe's runtime proof path, but
 * proves Edge `/interact` beacons (with healCorrelationId) instead of AA `b/ss`.
 */
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"
import {
  updateHealRecordVerification,
  type HealVerificationResult,
  type HealVerificationStatus,
} from "@/lib/audit-heal-records"
import { mapCanonicalVerificationStatus } from "@/lib/heal-recheck"
import type { HealBeforeSnapshot } from "@/lib/audit-adobe-heal-verify"

export type AepProofRow = {
  row_key?: string
  scenario_id?: string
  status?: string
  expected_event_type?: string
  note?: string
}

export type AepHealRuntimeProofResponse = {
  status?: string
  reason?: string
  verification_status?: string
  proof?: {
    all_pass?: boolean
    rows?: AepProofRow[]
    summary?: Record<string, number>
    correlation_id?: string
    url?: string
  }
  rows?: AepProofRow[]
}

export type AepHealVerificationSummary = {
  rowResults: Record<string, HealVerificationResult>
  verificationStatus?: HealVerificationStatus
  error?: string | null
}

function mapProofRowStatus(raw?: string | null): HealVerificationStatus {
  const normalized = String(raw || "")
    .trim()
    .toUpperCase()
  // Binary UX: correct /interact for this interaction = passed; anything else = failed.
  if (normalized === "PASS") return "verified"
  return "failed"
}

function proofRowsFromResponse(response: AepHealRuntimeProofResponse): AepProofRow[] {
  const nested = response.proof?.rows
  if (Array.isArray(nested) && nested.length) return nested
  if (Array.isArray(response.rows) && response.rows.length) return response.rows
  return []
}

function matchProofRow(
  rows: AepProofRow[],
  scenarioId: string,
  storageKey: string
): AepProofRow | undefined {
  const scenario = String(scenarioId || "").trim().toLowerCase()
  const key = String(storageKey || "").trim().toLowerCase()
  if (scenario) {
    const byScenario = rows.find(
      (row) => String(row.scenario_id || "").trim().toLowerCase() === scenario
    )
    if (byScenario) return byScenario
  }
  if (key) {
    const byKey = rows.find((row) => {
      const rowKey = String(row.row_key || "").trim().toLowerCase()
      return rowKey && (rowKey === key || key.includes(rowKey) || rowKey === scenario)
    })
    if (byKey) return byKey
  }
  return undefined
}

/** Map AEP `/interact` proof rows onto heal storage keys (before snapshots). */
export function buildAepHealVerificationResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  rowKeys: string[]
  proof: AepHealRuntimeProofResponse
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}
  const proofRows = proofRowsFromResponse(input.proof)
  const topStatus = mapCanonicalVerificationStatus(input.proof.verification_status)
  const proofStatus = String(input.proof.status || "").trim().toLowerCase()
  const skippedOrUnverifiable =
    proofStatus === "skipped" || proofStatus === "unverifiable"

  const keys =
    input.rowKeys.length > 0
      ? input.rowKeys
      : Object.keys(input.beforeSnapshots || {})

  keys.forEach((storageKey) => {
    const snapshot = input.beforeSnapshots[storageKey]
    const scenarioId = String(snapshot?.scenarioId || "").trim()
    const url = String(snapshot?.url || storageKey.split("::")[0] || "").trim()
    const matched = matchProofRow(proofRows, scenarioId, storageKey)

    let verificationStatus: HealVerificationStatus
    if (matched) {
      verificationStatus = mapProofRowStatus(matched.status)
    } else if (skippedOrUnverifiable) {
      verificationStatus = "failed"
    } else if (topStatus === "verified") {
      verificationStatus = "verified"
    } else {
      // No matching /interact, wrong event, or inconclusive → failed.
      verificationStatus = "failed"
    }

    const afterStatus = verificationStatus === "verified" ? "PASS" : "FAIL"

    const errors: string[] = []
    if (matched?.note) errors.push(String(matched.note))
    if (input.proof.reason) errors.push(String(input.proof.reason))

    results[storageKey] = {
      scenarioId: scenarioId || matched?.scenario_id || storageKey,
      url,
      category: snapshot?.category,
      beforeStatus: String(snapshot?.status || "FAIL"),
      afterStatus,
      verificationStatus,
      analyticsProof: {
        network_beacon: verificationStatus === "verified",
        payload_mapping: verificationStatus === "verified",
      },
      proofErrors: errors.length ? errors : undefined,
    }
  })

  return results
}

export async function runAepHealRuntimeProof(input: {
  projectId: number
  configId: number
  signal?: AbortSignal
}): Promise<AepHealRuntimeProofResponse> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/aep/heal-runtime-proof`, {
    method: "POST",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify({
      project_id: input.projectId,
      config_id: input.configId,
    }),
    signal: input.signal,
  })
  if (!response.ok) {
    const text = await response.text().catch(() => "")
    throw new Error(
      text || `AEP heal runtime proof failed (${response.status}).`
    )
  }
  return (await response.json()) as AepHealRuntimeProofResponse
}

/**
 * After AEP Auto Heal publish: drive interactions and confirm each healed row's
 * `/interact` beacon (correlation id), then write verified/failed onto heal records.
 */
export async function runAepPostHealVerification(input: {
  projectId: number
  configId: number
  rowKeys: string[]
  beforeSnapshots?: Record<string, HealBeforeSnapshot>
  /** Allow Launch/Edge library propagation before capturing beacons. */
  settleMs?: number
  signal?: AbortSignal
}): Promise<AepHealVerificationSummary> {
  if (input.signal?.aborted) {
    return { rowResults: {}, error: "aborted" }
  }

  const settleMs = input.settleMs ?? 4000
  if (settleMs > 0) {
    await new Promise<void>((resolve, reject) => {
      const timer = window.setTimeout(() => resolve(), settleMs)
      const onAbort = () => {
        window.clearTimeout(timer)
        reject(new DOMException("Aborted", "AbortError"))
      }
      if (input.signal) {
        if (input.signal.aborted) {
          onAbort()
          return
        }
        input.signal.addEventListener("abort", onAbort, { once: true })
      }
    }).catch((err) => {
      if (err instanceof DOMException && err.name === "AbortError") {
        throw err
      }
      throw err
    })
  }

  if (input.signal?.aborted) {
    return { rowResults: {}, error: "aborted" }
  }

  const proof = await runAepHealRuntimeProof({
    projectId: input.projectId,
    configId: input.configId,
    signal: input.signal,
  })

  const beforeSnapshots = input.beforeSnapshots || {}
  const rowResults = buildAepHealVerificationResults({
    beforeSnapshots,
    rowKeys: input.rowKeys,
    proof,
  })

  if (Object.keys(rowResults).length > 0) {
    updateHealRecordVerification(input.projectId, rowResults)
  }

  return {
    rowResults,
    verificationStatus: mapCanonicalVerificationStatus(proof.verification_status),
    error: proof.reason || null,
  }
}

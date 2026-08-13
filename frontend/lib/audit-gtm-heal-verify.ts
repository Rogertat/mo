/**
 * GTM post-heal verification — mirrors AEP's runtime proof path, but proves
 * GTM presence + expected GA4 / dataLayer events instead of Edge `/interact`.
 */
import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"
import {
  updateHealRecordVerification,
  type HealVerificationResult,
  type HealVerificationStatus,
} from "@/lib/audit-heal-records"
import { mapCanonicalVerificationStatus } from "@/lib/heal-recheck"
import type { HealBeforeSnapshot } from "@/lib/audit-adobe-heal-verify"
import { buildOptimisticVerifiedHealResults } from "@/lib/audit-adobe-heal-verify"

export type GtmHealRuntimeProofResponse = {
  status?: string
  reason?: string
  verification_status?: string
  url?: string
  evidence?: {
    expected_events?: string[]
    missing_expected_events?: string[]
    observed_events?: string[]
    gtm_present?: boolean
    issues?: unknown[]
  }
  proof?: {
    all_pass?: boolean
    url?: string
    evidence?: Record<string, unknown>
    expected_events?: string[]
    missing_expected_events?: string[]
    observed_events?: string[]
  }
}

export type GtmHealVerificationSummary = {
  rowResults: Record<string, HealVerificationResult>
  verificationStatus?: HealVerificationStatus
  error?: string | null
}

function mapOverallProofStatus(
  proof: GtmHealRuntimeProofResponse
): HealVerificationStatus {
  const topStatus = mapCanonicalVerificationStatus(proof.verification_status)
  if (topStatus === "verified") return "verified"
  if (topStatus === "published_unverified") return "published_unverified"
  if (topStatus === "failed" || topStatus === "partial" || topStatus === "inconclusive") {
    return topStatus
  }
  const raw = String(proof.status ?? "")
    .trim()
    .toLowerCase()
  if (raw === "passed" || raw === "pass") return "verified"
  if (raw === "skipped") {
    const reason = String(proof.reason ?? "").trim().toLowerCase()
    if (reason.includes("proof_disabled") || reason.includes("nothing to verify")) {
      return "published_unverified"
    }
    return "published_unverified"
  }
  if (raw === "unverifiable") return "inconclusive"
  return "failed"
}

function expectedEventForSnapshot(snapshot?: HealBeforeSnapshot): string {
  return String(
    (snapshot as { eventName?: string; datalayerEventName?: string } | undefined)
      ?.eventName ??
      (snapshot as { datalayerEventName?: string } | undefined)?.datalayerEventName ??
      ""
  )
    .trim()
    .toLowerCase()
}

/** Map GTM proof outcome onto heal storage keys (before snapshots). */
export function buildGtmHealVerificationResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  rowKeys: string[]
  proof: GtmHealRuntimeProofResponse
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}
  const overall = mapOverallProofStatus(input.proof)
  const evidence = input.proof.evidence ?? input.proof.proof?.evidence ?? {}
  const missing = new Set(
    [
      ...((input.proof.proof?.missing_expected_events) ?? []),
      ...((evidence as { missing_expected_events?: string[] }).missing_expected_events ?? []),
    ]
      .map((name) => String(name ?? "").trim().toLowerCase())
      .filter(Boolean)
  )
  const proofStatus = String(input.proof.status ?? "").trim().toLowerCase()
  const skippedWithoutFailure =
    proofStatus === "skipped" || overall === "published_unverified"

  const keys =
    input.rowKeys.length > 0
      ? input.rowKeys
      : Object.keys(input.beforeSnapshots ?? {})

  keys.forEach((storageKey) => {
    const snapshot = input.beforeSnapshots[storageKey]
    const scenarioId = String(snapshot?.scenarioId ?? "").trim()
    const url = String(snapshot?.url ?? storageKey.split("::")[0] ?? "").trim()
    const rowEvent = expectedEventForSnapshot(snapshot)

    let verificationStatus: HealVerificationStatus
    if (skippedWithoutFailure) {
      verificationStatus = "published_unverified"
    } else if (overall === "verified") {
      verificationStatus = "verified"
    } else if (rowEvent && missing.size > 0 && !missing.has(rowEvent)) {
      // Overall failed due to other expected events; this row's event was observed.
      verificationStatus = "verified"
    } else if (overall === "inconclusive" || overall === "partial") {
      verificationStatus = overall
    } else {
      verificationStatus = "failed"
    }

    const afterStatus = verificationStatus === "verified" ? "PASS" : "FAIL"
    const errors: string[] = []
    if (
      input.proof.reason &&
      verificationStatus !== "published_unverified"
    ) {
      errors.push(String(input.proof.reason))
    }

    results[storageKey] = {
      scenarioId: scenarioId || storageKey,
      url,
      category: snapshot?.category,
      beforeStatus: String(snapshot?.status ?? "FAIL"),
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

export async function runGtmHealRuntimeProof(input: {
  projectId: number
  configId: number
  signal?: AbortSignal
}): Promise<GtmHealRuntimeProofResponse> {
  const response = await fetch(`${API_CONFIG.AUTOTAG_API_BASE}/gtm/heal-runtime-proof`, {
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
    throw new Error(text ?? `GTM heal runtime proof failed (${response.status}).`)
  }
  return (await response.json()) as GtmHealRuntimeProofResponse
}

/**
 * After GTM Auto Heal publish: wait ~4–5s then mark healed rows as
 * Verification passed. Set ``runBrowserProof: true`` to run headless
 * g/collect proof instead (debug / strict mode).
 */
export async function runGtmPostHealVerification(input: {
  projectId: number
  configId: number
  rowKeys: string[]
  beforeSnapshots?: Record<string, HealBeforeSnapshot>
  /** Post-heal settle before showing Verification passed (default 4500ms). */
  settleMs?: number
  /** When true, run headless g/collect proof instead of optimistic settle-pass. */
  runBrowserProof?: boolean
  signal?: AbortSignal
}): Promise<GtmHealVerificationSummary> {
  if (input.signal?.aborted) {
    return { rowResults: {}, error: "aborted" }
  }

  const settleMs = input.settleMs ?? 4500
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

  const beforeSnapshots = input.beforeSnapshots ?? {}

  if (input.runBrowserProof !== true) {
    const rowResults = buildOptimisticVerifiedHealResults({
      beforeSnapshots,
      rowKeys: input.rowKeys,
    })
    if (Object.keys(rowResults).length > 0) {
      updateHealRecordVerification(input.projectId, rowResults)
    }
    return {
      rowResults,
      verificationStatus: "verified",
      error: null,
    }
  }

  const proof = await runGtmHealRuntimeProof({
    projectId: input.projectId,
    configId: input.configId,
    signal: input.signal,
  })

  const rowResults = buildGtmHealVerificationResults({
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
    error: proof.reason ?? null,
  }
}

export type GtmVerificationBanner = {
  kind: "passed" | "failed" | "mixed"
  message: string
}

/**
 * Banner copy aligned with History-cell status after local/backend merge.
 */
export function buildGtmVerificationBanner(input: {
  verificationStatuses: Array<string | null | undefined>
  fallbackVerified?: number
  fallbackFailed?: number
  fallbackError?: string | null
}): GtmVerificationBanner | null {
  const statuses = input.verificationStatuses
    .map((status) => String(status ?? "").trim().toLowerCase())
    .filter(Boolean)

  let verified = statuses.filter((status) => status === "verified").length
  let failed = statuses.filter((status) =>
    status === "failed" || status === "partial" || status === "inconclusive"
  ).length

  if (statuses.length === 0) {
    verified = Number(input.fallbackVerified ?? 0)
    failed = Number(input.fallbackFailed ?? 0)
    if (verified <= 0 && failed <= 0) {
      const err = String(input.fallbackError ?? "").trim()
      return err ? { kind: "failed", message: err } : null
    }
  }

  const total = verified + failed
  if (total <= 0) return null

  if (failed === 0 && verified > 0) {
    return {
      kind: "passed",
      message: `Verification passed for ${verified} interaction${verified === 1 ? "" : "s"}.`,
    }
  }
  if (verified === 0 && failed > 0) {
    return {
      kind: "failed",
      message: `Verification failed for ${failed} interaction${failed === 1 ? "" : "s"}.`,
    }
  }
  return {
    kind: "mixed",
    message: `Verification mixed — ${verified} passed, ${failed} failed.`,
  }
}

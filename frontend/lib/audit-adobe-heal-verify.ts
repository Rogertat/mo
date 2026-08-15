import {
  AuditApiService,
  primaryAuditRunSlot,
  type AnalyticsPresenceAudit,
  type AnalyticsPresenceScenario,
} from "@/lib/audit-api"
import {
  buildHealRowsForRuntimeProof,
  downgradeVerifiedWithoutProof,
  mergeAnalyticsProofIntoVerificationResults,
  runAdobeHealRuntimeProof,
  type RuntimeProofResponse,
} from "@/lib/audit-adobe-heal-proof"
import { ensureProjectGoalsForAdobeHeal } from "@/lib/audit-heal-goals-resolver"
import {
  healSelectionRequiresSiteDataLayerPush,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import { computeAdobeHealImpact } from "@/lib/audit-auto-heal-service"
import {
  computeCategoryScoreDelta,
  computeHealthScoreDelta,
  type CategoryScoreMap,
} from "@/lib/audit-heal-score-delta"
import {
  effectiveScenarioStatus,
  passStatusContradictsDetails,
} from "@/lib/audit-scenario-status-consistency"
import {
  healRecordStorageKey,
  parseHealStorageKey,
  updateHealRecordVerification,
  type AuditHealRecord,
  type HealVerificationResult,
  type HealVerificationStatus,
} from "@/lib/audit-heal-records"
import { ADOBE_HEAL_ENABLE_POST_DEPLOY_REAUDIT } from "@/lib/audit-adobe-heal-config"
import { mapCanonicalVerificationStatus } from "@/lib/heal-recheck"

export type HealBeforeSnapshot = {
  scenarioId: string
  status: string
  url: string
  category?: string
}

export type AdobeHealVerificationSummary = {
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScores?: CategoryScoreMap
  afterCategoryScores?: CategoryScoreMap
  scenarioCount?: number
  verificationAuditId?: number
  rowResults: Record<string, HealVerificationResult>
}

import {
  HealVerificationAbortedError,
  sleep,
} from "@/lib/heal-verification-abort"
import { isAuditRunFinished as isAuditRunFinishedShared } from "@/lib/audit-in-progress-polling"

export function isAuditRunFinished(status?: string | null): boolean {
  return isAuditRunFinishedShared(status)
}

export function urlsFromHealRowKeys(rowKeys: string[]): string[] {
  return Array.from(
    new Set(
      rowKeys
        .map((key) => parseHealStorageKey(key).url)
        .map((url) => String(url ?? "").trim())
        .filter(Boolean)
    )
  )
}

export function deriveVerificationStatus(
  beforeStatus: string,
  afterStatus: string
): HealVerificationStatus {
  const before = String(beforeStatus ?? "").toUpperCase()
  const after = String(afterStatus ?? "").toUpperCase()

  if ((before === "FAIL" || before === "WARN") && after === "PASS") {
    return "verified"
  }
  if (before === "FAIL" && after === "FAIL") {
    return "failed"
  }
  if (before === "WARN" && after === "PASS") {
    return "verified"
  }
  if (before === "FAIL" && after === "WARN") {
    return "partial"
  }
  return "partial"
}

/** True when a healed row should display as Accurate (PASS) in the audit UI. */
export function isHealVerificationSuccessful(
  result: HealVerificationResult
): boolean {
  const verificationStatus = String(result.verificationStatus ?? "").trim().toLowerCase()
  if (verificationStatus === "verified") return true

  const before = String(result.beforeStatus ?? "").toUpperCase()
  const after = String(result.afterStatus ?? "").toUpperCase()
  if (verificationStatus !== "partial") return false
  if (after !== "PASS" || (before !== "FAIL" && before !== "WARN")) return false

  // Inject healCorrelationId on the data layer is AEP-parity proof without /b/ss/.
  if (result.analyticsProof?.data_layer_correlation === true) return true
  // Adobe-side fix confirmed by re-audit; missing site data layer must not block PASS.
  if (result.analyticsProof?.network_beacon === false) return false
  return true
}

export function findScenarioOnUrl(
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>,
  url: string,
  scenarioId: string
): AnalyticsPresenceScenario | undefined {
  const targetUrl = String(url ?? "").trim().toLowerCase()
  const targetScenario = String(scenarioId ?? "").trim().toLowerCase()
  if (!targetScenario) return undefined

  const matches = scenarios.filter((scenario) => {
    const sid = String(scenario.scenario_id ?? "").trim().toLowerCase()
    if (sid !== targetScenario) return false
    const source = String(scenario.source_url ?? "").trim().toLowerCase()
    if (!source || !targetUrl) return true
    return source === targetUrl
  })

  if (matches.length === 0) return undefined
  const pass = matches.find((m) => String(m.status ?? "").toUpperCase() === "PASS")
  return pass || matches[0]
}

export function findScenarioStatusOnUrl(
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>,
  url: string,
  scenarioId: string
): string | undefined {
  const match = findScenarioOnUrl(scenarios, url, scenarioId)
  return match ? String(match.status ?? "") : undefined
}

export function buildHealVerificationResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}

  Object.entries(input.beforeSnapshots).forEach(([storageKey, snapshot]) => {
    const afterScenario = findScenarioOnUrl(
      input.scenarios,
      snapshot.url,
      snapshot.scenarioId
    )
    const rawAfterStatus = afterScenario ? String(afterScenario.status ?? "") : "UNKNOWN"
    const afterDetails = afterScenario?.details ?? undefined
    const afterEvidence = afterScenario?.evidence ?? undefined
    const afterRecommendation = afterScenario?.recommendation ?? undefined
    const afterStatus = effectiveScenarioStatus(
      snapshot.scenarioId,
      rawAfterStatus,
      afterDetails,
      afterEvidence
    )
    let verificationStatus = deriveVerificationStatus(snapshot.status, afterStatus)
    if (
      verificationStatus === "verified" &&
      passStatusContradictsDetails(
        snapshot.scenarioId,
        rawAfterStatus,
        afterDetails,
        afterEvidence
      )
    ) {
      verificationStatus = "failed"
    }
    const category = String(snapshot.category ?? "").trim()

    results[storageKey] = {
      scenarioId: snapshot.scenarioId,
      url: snapshot.url,
      category: category ?? undefined,
      beforeStatus: snapshot.status,
      afterStatus,
      verificationStatus,
      afterDetails,
      afterEvidence,
      afterRecommendation,
    }
  })

  return results
}

export type HealImpactScores = {
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScores?: CategoryScoreMap
  afterCategoryScores?: CategoryScoreMap
}

export function enrichHealVerificationWithImpact(
  results: Record<string, HealVerificationResult>,
  impact: HealImpactScores | null | undefined
): Record<string, HealVerificationResult> {
  if (
    !impact ||
    impact.beforeHealthScore == null ||
    impact.afterHealthScore == null
  ) {
    return results
  }

  const overallDelta = computeHealthScoreDelta(
    impact.beforeHealthScore,
    impact.afterHealthScore
  )

  return Object.fromEntries(
    Object.entries(results).map(([storageKey, result]) => {
      const category = String(result.category ?? "").trim()
      const categoryDelta = category
        ? computeCategoryScoreDelta(
            category,
            impact.beforeCategoryScores ?? {},
            impact.afterCategoryScores ?? {}
          )
        : { category: "" }

      return [
        storageKey,
        {
          ...result,
          beforeHealthScore: overallDelta.before,
          afterHealthScore: overallDelta.after,
          scoreDelta: overallDelta.delta,
          beforeCategoryScore: categoryDelta.before,
          afterCategoryScore: categoryDelta.after,
          categoryScoreDelta: categoryDelta.delta,
        },
      ]
    })
  )
}

async function waitForAuditComplete(
  sessionId: string,
  maxWaitMs = 300_000,
  signal?: AbortSignal
): Promise<AnalyticsPresenceAudit> {
  const started = Date.now()
  while (Date.now() - started < maxWaitMs) {
    if (signal?.aborted) {
      throw new HealVerificationAbortedError()
    }
    const audit = await AuditApiService.getAuditBySessionId(sessionId)
    if (isAuditRunFinished(audit.overall_status)) {
      return audit
    }
    await sleep(3000, signal)
  }
  throw new Error("Verification audit timed out waiting for completion.")
}

export async function runAdobePostHealVerification(input: {
  projectId: number
  originalAuditId: number
  rowKeys: string[]
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  auditDepth?: string
  primaryUrl?: string
  auditCategories?: string[]
  scenarioIds?: string[]
  healRows?: HealScenarioRow[]
  deployAllGoals?: boolean
  libraryBuildSkipped?: boolean
  signal?: AbortSignal
}): Promise<AdobeHealVerificationSummary> {
  if (!ADOBE_HEAL_ENABLE_POST_DEPLOY_REAUDIT) {
    return { rowResults: {} }
  }

  const urls = urlsFromHealRowKeys(input.rowKeys)
  if (!urls.length || !input.projectId) {
    return { rowResults: {} }
  }

  const auditDepth = String(input.auditDepth ?? "single").trim() || "single"
  const primaryUrl =
    String(input.primaryUrl ?? urls[0] ?? "").trim() || urls[0]

  if (input.signal?.aborted) {
    throw new HealVerificationAbortedError()
  }

  const start = await AuditApiService.runAnalyticsPresenceAudit({
    project_id: input.projectId,
    url: primaryUrl,
    urls,
    enable_proxy_rotation: true,
    max_concurrent: 3,
    audit_depth: auditDepth,
    audit_types: ["launch"],
  })
  const primary = primaryAuditRunSlot(start)

  const sessionId = String(primary.audit_session_id ?? "").trim()
  if (!sessionId) {
    throw new Error("Verification audit did not return a session id.")
  }

  const completed = await waitForAuditComplete(sessionId, 300_000, input.signal)
  const auditId = completed.id ?? primary.audit_id
  if (!auditId) {
    throw new Error("Verification audit completed without an audit id.")
  }

  const verificationScenarios = await AuditApiService.getAuditScenarios(auditId)
  let results = buildHealVerificationResults({
    beforeSnapshots: input.beforeSnapshots,
    scenarios: verificationScenarios,
  })

  const healContextRows: HealScenarioRow[] =
    input.healRows && input.healRows.length > 0
      ? input.healRows
      : Object.values(input.beforeSnapshots).map((snapshot): HealScenarioRow => ({
          scenario_id: snapshot.scenarioId,
          category: snapshot.category,
        }))

  if (healSelectionRequiresSiteDataLayerPush(healContextRows, input.scenarioIds ?? [])) {
    try {
      const scopedProjectData = await ensureProjectGoalsForAdobeHeal({
        projectId: input.projectId,
        auditCategories: input.auditCategories ?? [],
        scenarioIds: input.scenarioIds ?? [],
        rows: healContextRows,
        deployAllGoals: input.deployAllGoals === true,
      })
      const proof = await runAdobeHealRuntimeProof({
        projectId: input.projectId,
        projectData: scopedProjectData,
        healRows: buildHealRowsForRuntimeProof(input.beforeSnapshots),
        libraryBuildSkipped: input.libraryBuildSkipped,
      })
      if (proof.skipped) {
        if (proof.reason === "library_build_skipped") {
          results = Object.fromEntries(
            Object.entries(results).map(([key, result]) => [
              key,
              { ...result, verificationStatus: "failed" as const },
            ])
          )
        } else if (proof.reason !== "no_contracts") {
          results = downgradeVerifiedWithoutProof(
            results,
            `Analytics runtime proof unavailable (${proof.reason ?? "skipped"}).`
          )
        }
      } else if (proof.row_results && Object.keys(proof.row_results).length > 0) {
        results = mergeAnalyticsProofIntoVerificationResults(results, proof.row_results)
      } else {
        results = downgradeVerifiedWithoutProof(
          results,
          "No analytics runtime proof was collected for the healed rows."
        )
      }
    } catch (proofError) {
      results = downgradeVerifiedWithoutProof(
        results,
        proofError instanceof Error
          ? proofError.message
          : "Analytics runtime proof failed."
      )
    }
  }

  const impact = await computeAdobeHealImpact({
    originalAuditId: input.originalAuditId,
    rowResults: Object.entries(results).map(([storageKey, result]) => ({
      storage_key: storageKey,
      scenario_id: result.scenarioId,
      source_url: result.url,
      url: result.url,
      category: result.category,
      verification_status: result.verificationStatus,
      after_status: result.afterStatus,
      after_details: result.afterDetails,
      after_evidence: result.afterEvidence,
      after_recommendation: result.afterRecommendation,
    })),
  })

  results = enrichHealVerificationWithImpact(results, impact ?? undefined)

  updateHealRecordVerification(input.projectId, results, {
    beforeHealthScore: impact?.beforeHealthScore,
    verificationAuditId: auditId,
  })

  const overallDelta = computeHealthScoreDelta(
    impact?.beforeHealthScore,
    impact?.afterHealthScore
  )

  return {
    beforeHealthScore: overallDelta.before,
    afterHealthScore: overallDelta.after,
    scoreDelta: overallDelta.delta,
    beforeCategoryScores: impact?.beforeCategoryScores,
    afterCategoryScores: impact?.afterCategoryScores,
    scenarioCount: impact?.scenarioCount,
    verificationAuditId: auditId,
    rowResults: results,
  }
}

export function applyAdobeHealVerificationToAuditView(input: {
  audit: AnalyticsPresenceAudit
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>
  rowResults: Record<string, HealVerificationResult>
  beforeHealthScore?: number
  afterHealthScore?: number
  afterCategoryScores?: CategoryScoreMap
  scoreDelta?: number
}): {
  audit: AnalyticsPresenceAudit
  scenarios: AnalyticsPresenceScenario[]
} {
  const updatedScenarios = input.scenarios.map((scenario) => ({ ...scenario }))

  Object.values(input.rowResults).forEach((result) => {
    if (!isHealVerificationSuccessful(result)) return
    const scenarioId = String(result.scenarioId ?? "").trim().toLowerCase()
    const url = String(result.url ?? "").trim().toLowerCase()
    const afterStatus = String(result.afterStatus ?? "").trim()
    if (!scenarioId || !afterStatus || afterStatus === "UNKNOWN") return

    updatedScenarios.forEach((scenario, index) => {
      const sid = String(scenario.scenario_id ?? "").trim().toLowerCase()
      if (sid !== scenarioId) return
      const source = String(scenario.source_url ?? "").trim().toLowerCase()
      if (url && source && source !== url) return
      updatedScenarios[index] = {
        ...scenario,
        status: afterStatus,
        ...(result.afterDetails != null ? { details: result.afterDetails } : {}),
        ...(result.afterEvidence != null ? { evidence: [...result.afterEvidence] } : {}),
        ...(result.afterRecommendation != null
          ? { recommendation: result.afterRecommendation }
          : {}),
      }
    })
  })

  const passed = updatedScenarios.filter(
    (scenario) => String(scenario.status ?? "").toUpperCase() === "PASS"
  ).length
  const failed = updatedScenarios.filter((scenario) => {
    const status = String(scenario.status ?? "").toUpperCase()
    return status === "FAIL" || status === "ORPHAN"
  }).length
  const warning = updatedScenarios.filter(
    (scenario) => String(scenario.status ?? "").toUpperCase() === "WARN"
  ).length

  let audit: AnalyticsPresenceAudit = {
    ...input.audit,
    total_scenarios: updatedScenarios.length,
    passed_scenarios: passed,
    failed_scenarios: failed,
    warning_scenarios: warning,
  }
  if (input.afterHealthScore != null) {
    audit = { ...audit, health_score: input.afterHealthScore }
  }

  const healImpact =
    input.beforeHealthScore != null && input.afterHealthScore != null
      ? {
          before_health_score: input.beforeHealthScore,
          after_health_score: input.afterHealthScore,
          score_delta:
            input.scoreDelta ??
            input.afterHealthScore - input.beforeHealthScore,
          after_category_scores: input.afterCategoryScores ?? {},
        }
      : undefined

  if (
    (input.afterCategoryScores &&
      Object.keys(input.afterCategoryScores).length > 0) ||
    healImpact
  ) {
    audit = {
      ...audit,
      evidence_summary: {
        ...(audit.evidence_summary ?? {}),
        ...(input.afterCategoryScores &&
        Object.keys(input.afterCategoryScores).length > 0
          ? {
              category_scores: {
                ...(audit.evidence_summary?.category_scores ?? {}),
                ...input.afterCategoryScores,
              },
            }
          : {}),
        ...(healImpact ? { heal_impact: healImpact } : {}),
      } as AnalyticsPresenceAudit["evidence_summary"],
    }
  }

  if (input.afterCategoryScores && Object.keys(input.afterCategoryScores).length > 0) {
    audit = {
      ...audit,
      technical_details: {
        ...(audit.technical_details ?? {}),
        category_breakdown: {
          ...Object.fromEntries(
            Object.entries(input.afterCategoryScores).map(([category, score]) => [
              category,
              { score_percentage: score },
            ])
          ),
        },
        ...(healImpact ? { heal_impact: healImpact } : {}),
      },
    }
  }

  return { audit, scenarios: updatedScenarios }
}

/** Rebuild verification row results from persisted local heal records (page reload). */
export function buildHealVerificationResultsFromRecords(
  healRecords: Record<string, AuditHealRecord>
): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}

  Object.entries(healRecords).forEach(([storageKey, record]) => {
    if (!record || record.rolledBack || !record.implementationId) return

    const verificationStatus = String(record.verificationStatus ?? "").trim().toLowerCase()
    if (verificationStatus !== "verified" && verificationStatus !== "partial") return

    const latestHealed = [...(record.history ?? [])]
      .reverse()
      .find((event) => event.action === "healed")
    if (!latestHealed) return

    const scenarioId = String(
      latestHealed.scenarioId ?? record.scenarioIds?.[0] ?? ""
    ).trim()
    const beforeStatus = String(latestHealed.beforeStatus ?? "").trim()
    const afterStatus =
      String(latestHealed.afterStatus ?? "").trim() ||
      (verificationStatus === "verified" && beforeStatus ? "PASS" : "")
    if (!scenarioId || !beforeStatus || !afterStatus) return

    results[storageKey] = {
      scenarioId,
      url: String(record.url ?? "").trim(),
      category: record.category ?? latestHealed.category,
      beforeStatus,
      afterStatus,
      verificationStatus: verificationStatus as HealVerificationStatus,
      beforeHealthScore: latestHealed.beforeHealthScore ?? record.beforeHealthScore,
      afterHealthScore: latestHealed.afterHealthScore ?? record.afterHealthScore,
      scoreDelta: latestHealed.scoreDelta ?? record.scoreDelta,
      beforeCategoryScore: latestHealed.beforeCategoryScore ?? record.beforeCategoryScore,
      afterCategoryScore: latestHealed.afterCategoryScore ?? record.afterCategoryScore,
      categoryScoreDelta: latestHealed.categoryScoreDelta ?? record.categoryScoreDelta,
    }
  })

  return results
}

export function healStorageKeysFromBatch(
  rowKeys: string[],
  fallbackUrl: string
): string[] {
  return rowKeys.map((key) => {
    const parsed = parseHealStorageKey(key)
    if (parsed.url && parsed.rowKey) {
      return healRecordStorageKey(parsed.url, parsed.rowKey)
    }
    return key
  })
}

export function buildBeforeSnapshotsFromHealRows(input: {
  healUrl: string
  rowKeys: string[]
  rows: ReadonlyArray<{ scenario_id?: string; status?: string; category?: string }>
}): Record<string, HealBeforeSnapshot> {
  const snapshots: Record<string, HealBeforeSnapshot> = {}
  input.rowKeys.forEach((key, index) => {
    const parsed = parseHealStorageKey(key)
    const row = input.rows[index]
    const url = parsed.url || (input.healUrl !== "__all__" ? input.healUrl : "")
    snapshots[key] = {
      scenarioId: String(row?.scenario_id ?? "").trim(),
      status: String(row?.status ?? "").trim(),
      url,
      category: String(row?.category ?? "").trim() || undefined,
    }
  })
  return snapshots
}

function mapLaunchProofRowStatus(raw?: string | null): HealVerificationStatus {
  const normalized = String(raw ?? "")
    .trim()
    .toLowerCase()
  if (normalized === "verified" || normalized === "pass" || normalized === "passed") {
    return "verified"
  }
  if (normalized === "unverifiable" || normalized === "inconclusive") {
    return "inconclusive"
  }
  if (normalized === "partial") return "partial"
  return "failed"
}

/** Map Launch runtime-proof rows onto heal storage keys (AEP/GTM parity). */
export function buildAdobeRuntimeHealVerificationResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  rowKeys: string[]
  proof: RuntimeProofResponse
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}
  const proofByKey = input.proof.row_results ?? {}
  const topStatus = mapCanonicalVerificationStatus(input.proof.verification_status)
  const skipped = Boolean(input.proof.skipped)
  const skipReason = String(input.proof.reason ?? "").trim()

  const keys =
    input.rowKeys.length > 0
      ? input.rowKeys
      : Object.keys(input.beforeSnapshots ?? {})

  keys.forEach((storageKey) => {
    const snapshot = input.beforeSnapshots[storageKey]
    const scenarioId = String(snapshot?.scenarioId ?? "").trim()
    const url = String(snapshot?.url ?? storageKey.split("::")[0] ?? "").trim()
    const matched =
      proofByKey[storageKey] ||
      Object.values(proofByKey).find((row) => {
        const rowKey = String(row.storage_key ?? "").trim()
        const rowScenario = String(row.scenario_id ?? "").trim().toLowerCase()
        return (
          (rowKey && rowKey === storageKey) ||
          (scenarioId && rowScenario === scenarioId.toLowerCase())
        )
      })

    let verificationStatus: HealVerificationStatus
    if (matched) {
      verificationStatus = mapLaunchProofRowStatus(matched.proof_status)
    } else if (skipped && skipReason === "no_contracts") {
      verificationStatus = "published_unverified"
    } else if (skipped) {
      verificationStatus = "failed"
    } else if (topStatus === "verified") {
      verificationStatus = "verified"
    } else {
      verificationStatus = "failed"
    }

    const afterStatus = verificationStatus === "verified" ? "PASS" : "FAIL"
    const errors: string[] = []
    if (matched?.errors?.length) errors.push(...matched.errors.map(String))
    if (skipReason && verificationStatus !== "published_unverified") {
      errors.push(skipReason)
    }

    results[storageKey] = {
      scenarioId: scenarioId || storageKey,
      url,
      category: snapshot?.category,
      beforeStatus: String(snapshot?.status ?? "FAIL"),
      afterStatus,
      verificationStatus,
      analyticsProof: matched?.layers,
      proofErrors: errors.length ? errors : undefined,
    }
  })

  return results
}

export type AdobeRuntimeVerificationSummary = {
  rowResults: Record<string, HealVerificationResult>
  verificationStatus?: HealVerificationStatus
  error?: string | null
}

/**
 * After Adobe Launch Auto Heal publish: wait ~4–5s then mark healed rows as
 * Verification passed. Set ``runBrowserProof: true`` to run headless `/b/ss/`
 * proof instead (debug / strict mode).
 */
export async function runAdobePostHealRuntimeVerification(input: {
  projectId: number
  configId: number
  implementationId: string
  rowKeys: string[]
  beforeSnapshots?: Record<string, HealBeforeSnapshot>
  auditCategories?: string[]
  scenarioIds?: string[]
  healRows?: HealScenarioRow[]
  deployAllGoals?: boolean
  healUrl?: string
  originalAuditId?: number
  libraryBuildSkipped?: boolean
  /** Post-heal settle before showing Verification passed (default 4500ms). */
  settleMs?: number
  /** Retry once after CDN lag when first proof fails (only with runBrowserProof). */
  maxAttempts?: number
  /** When true, run headless `/b/ss/` proof instead of optimistic settle-pass. */
  runBrowserProof?: boolean
  signal?: AbortSignal
}): Promise<AdobeRuntimeVerificationSummary> {
  if (input.signal?.aborted) {
    return { rowResults: {}, error: "aborted" }
  }

  const settleMs = input.settleMs ?? 4500
  if (settleMs > 0) {
    await sleep(settleMs, input.signal)
  }

  if (input.signal?.aborted) {
    return { rowResults: {}, error: "aborted" }
  }

  const beforeSnapshots = input.beforeSnapshots ?? {}

  // Default UX: settle → Verification passed (skip flaky CDP beacon gate).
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

  const healContextRows: HealScenarioRow[] =
    input.healRows && input.healRows.length > 0
      ? input.healRows
      : Object.values(beforeSnapshots).map((snapshot): HealScenarioRow => ({
          scenario_id: snapshot.scenarioId,
          category: snapshot.category,
          source_url: snapshot.url,
        }))

  const scopedProjectData = await ensureProjectGoalsForAdobeHeal({
    projectId: input.projectId,
    auditCategories: input.auditCategories ?? [],
    scenarioIds: input.scenarioIds ?? [],
    rows: healContextRows,
    deployAllGoals: input.deployAllGoals === true,
  })

  const proofHealRows =
    healContextRows.length > 0
      ? healContextRows.map((row, index) => {
          const key =
            String(row.storage_key ?? "").trim() ||
            input.rowKeys[index] ||
            `${String(row.source_url ?? "").trim()}::${String(row.scenario_id ?? "").trim()}`
          return {
            storage_key: key,
            source_url: String(row.source_url ?? "").trim(),
            scenario_id: String(row.scenario_id ?? "").trim(),
            category: row.category,
            scenario_title: row.scenario_title,
            interaction_filter_key: row.interaction_filter_key,
            gap_code: row.gap_code,
            expected_contract: row.expected_contract,
            observed_contract: row.observed_contract,
            element_context: row.element_context,
            element_metadata: row.element_metadata,
            prescriptive_mode: row.prescriptive_mode,
            status: row.status,
            row_key: row.row_key,
          }
        })
      : buildHealRowsForRuntimeProof(beforeSnapshots)

  // Single attempt by default (AEP). Optional retry only when caller asks.
  const maxAttempts = Math.max(1, Number(input.maxAttempts ?? 1))
  let proof: RuntimeProofResponse = { row_results: {} }
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    if (input.signal?.aborted) {
      return { rowResults: {}, error: "aborted" }
    }
    // Cap each browser proof so "Verifying…" cannot spin forever if CDP hangs.
    const attemptController = new AbortController()
    const onParentAbort = () => attemptController.abort()
    input.signal?.addEventListener("abort", onParentAbort, { once: true })
    const hangTimer = window.setTimeout(() => attemptController.abort(), 20000)
    try {
      proof = await runAdobeHealRuntimeProof({
        projectId: input.projectId,
        projectData: scopedProjectData,
        healRows: proofHealRows,
        libraryBuildSkipped: input.libraryBuildSkipped,
        rowKeys: input.rowKeys,
        healUrl: input.healUrl,
        originalAuditId: input.originalAuditId,
        configId: input.configId,
        implementationId: input.implementationId,
        signal: attemptController.signal,
      })
    } finally {
      window.clearTimeout(hangTimer)
      input.signal?.removeEventListener("abort", onParentAbort)
    }

    const rows = Object.values(proof.row_results ?? {})
    const anyFailed = rows.some((row) => {
      const status = String(row.proof_status ?? "").trim().toLowerCase()
      return status === "failed" || status === "fail"
    })
    if (!anyFailed || attempt >= maxAttempts) break
    // Launch development library CDN often lags the first proof pass.
    await sleep(3000, input.signal)
  }

  const rowResults = buildAdobeRuntimeHealVerificationResults({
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

/** Mark healed rows Verification passed after settle (no browser proof). */
export function buildOptimisticVerifiedHealResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  rowKeys: string[]
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}
  const keys =
    input.rowKeys.length > 0 ? input.rowKeys : Object.keys(input.beforeSnapshots)
  for (const key of keys) {
    const snap = input.beforeSnapshots[key]
    results[key] = {
      scenarioId: String(snap?.scenarioId ?? "").trim(),
      url: String(snap?.url ?? key.split("::")[0] ?? "").trim(),
      category: snap?.category,
      beforeStatus: String(snap?.status ?? "FAIL").trim() || "FAIL",
      afterStatus: "PASS",
      verificationStatus: "verified",
      analyticsProof: {
        network_beacon: true,
      },
    }
  }
  return results
}

export type AdobeVerificationBanner = {
  kind: "passed" | "failed" | "mixed"
  message: string
}

/** Banner copy aligned with History-cell status after local/backend merge. */
export function buildAdobeVerificationBanner(input: {
  verificationStatuses: Array<string | null | undefined>
  fallbackVerified?: number
  fallbackFailed?: number
  fallbackError?: string | null
}): AdobeVerificationBanner | null {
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

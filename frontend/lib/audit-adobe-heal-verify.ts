import {
  AuditApiService,
  type AnalyticsPresenceAudit,
  type AnalyticsPresenceScenario,
} from "@/lib/audit-api"
import {
  buildHealRowsForRuntimeProof,
  downgradeVerifiedWithoutProof,
  mergeAnalyticsProofIntoVerificationResults,
  runAdobeHealRuntimeProof,
} from "@/lib/audit-adobe-heal-proof"
import { ensureProjectGoalsForAdobeHeal } from "@/lib/audit-heal-goals-resolver"
import {
  healSelectionRequiresSiteDataLayerPush,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import {
  computeCategoryScoreDelta,
  computeHealthScoreDelta,
  extractCategoryScoresFromAudit,
  type CategoryScoreMap,
} from "@/lib/audit-heal-score-delta"
import {
  healRecordStorageKey,
  parseHealStorageKey,
  updateHealRecordVerification,
  type HealVerificationResult,
  type HealVerificationStatus,
} from "@/lib/audit-heal-records"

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
  afterCategoryScores?: CategoryScoreMap
  verificationAuditId?: number
  rowResults: Record<string, HealVerificationResult>
}

const FINISHED_AUDIT_STATUSES = new Set([
  "COMPLETED",
  "PASS",
  "WARN",
  "FAIL",
  "ORPHAN",
  "POOR",
  "EXCELLENT",
  "GOOD",
  "FAIR",
  "CRITICAL",
  "CANCELLED",
])

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export function isAuditRunFinished(status?: string | null): boolean {
  if (!status) return false
  return FINISHED_AUDIT_STATUSES.has(String(status).toUpperCase())
}

export function urlsFromHealRowKeys(rowKeys: string[]): string[] {
  return Array.from(
    new Set(
      rowKeys
        .map((key) => parseHealStorageKey(key).url)
        .map((url) => String(url || "").trim())
        .filter(Boolean)
    )
  )
}

export function deriveVerificationStatus(
  beforeStatus: string,
  afterStatus: string
): HealVerificationStatus {
  const before = String(beforeStatus || "").toUpperCase()
  const after = String(afterStatus || "").toUpperCase()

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

export function findScenarioStatusOnUrl(
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>,
  url: string,
  scenarioId: string
): string | undefined {
  const targetUrl = String(url || "").trim().toLowerCase()
  const targetScenario = String(scenarioId || "").trim().toLowerCase()
  if (!targetScenario) return undefined

  const matches = scenarios.filter((scenario) => {
    const sid = String(scenario.scenario_id || "").trim().toLowerCase()
    if (sid !== targetScenario) return false
    const source = String(scenario.source_url || "").trim().toLowerCase()
    if (!source || !targetUrl) return true
    return source === targetUrl
  })

  if (matches.length === 0) return undefined
  const pass = matches.find((m) => String(m.status || "").toUpperCase() === "PASS")
  return String((pass || matches[0]).status || "")
}

export function buildHealVerificationResults(input: {
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>
  beforeHealthScore?: number
  afterHealthScore?: number
  beforeCategoryScores?: CategoryScoreMap
  afterCategoryScores?: CategoryScoreMap
}): Record<string, HealVerificationResult> {
  const results: Record<string, HealVerificationResult> = {}
  const overallDelta = computeHealthScoreDelta(
    input.beforeHealthScore,
    input.afterHealthScore
  )

  Object.entries(input.beforeSnapshots).forEach(([storageKey, snapshot]) => {
    const afterStatus =
      findScenarioStatusOnUrl(
        input.scenarios,
        snapshot.url,
        snapshot.scenarioId
      ) || "UNKNOWN"
    const verificationStatus = deriveVerificationStatus(
      snapshot.status,
      afterStatus
    )
    const category = String(snapshot.category || "").trim()
    const categoryDelta = category
      ? computeCategoryScoreDelta(
          category,
          input.beforeCategoryScores || {},
          input.afterCategoryScores || {}
        )
      : { category: "" }

    results[storageKey] = {
      scenarioId: snapshot.scenarioId,
      url: snapshot.url,
      category: category || undefined,
      beforeStatus: snapshot.status,
      afterStatus,
      verificationStatus,
      beforeHealthScore: overallDelta.before,
      afterHealthScore: overallDelta.after,
      scoreDelta: overallDelta.delta,
      beforeCategoryScore: categoryDelta.before,
      afterCategoryScore: categoryDelta.after,
      categoryScoreDelta: categoryDelta.delta,
    }
  })

  return results
}

async function waitForAuditComplete(
  sessionId: string,
  maxWaitMs = 300_000
): Promise<AnalyticsPresenceAudit> {
  const started = Date.now()
  while (Date.now() - started < maxWaitMs) {
    const audit = await AuditApiService.getAuditBySessionId(sessionId)
    if (isAuditRunFinished(audit.overall_status)) {
      return audit
    }
    await sleep(3000)
  }
  throw new Error("Verification audit timed out waiting for completion.")
}

export async function runAdobePostHealVerification(input: {
  projectId: number
  rowKeys: string[]
  beforeSnapshots: Record<string, HealBeforeSnapshot>
  beforeHealthScore?: number
  beforeCategoryScores?: CategoryScoreMap
  auditDepth?: string
  primaryUrl?: string
  auditCategories?: string[]
  scenarioIds?: string[]
  healRows?: HealScenarioRow[]
  deployAllGoals?: boolean
  libraryBuildSkipped?: boolean
}): Promise<AdobeHealVerificationSummary> {
  const urls = urlsFromHealRowKeys(input.rowKeys)
  if (!urls.length || !input.projectId) {
    return { rowResults: {} }
  }

  const auditDepth = String(input.auditDepth || "single").trim() || "single"
  const primaryUrl =
    String(input.primaryUrl || urls[0] || "").trim() || urls[0]

  const start = await AuditApiService.runAnalyticsPresenceAudit({
    project_id: input.projectId,
    url: primaryUrl,
    urls,
    enable_proxy_rotation: true,
    max_concurrent: 3,
    audit_depth: auditDepth,
    audit_type: "launch",
  })

  const sessionId = String(start.audit_session_id || "").trim()
  if (!sessionId) {
    throw new Error("Verification audit did not return a session id.")
  }

  const completed = await waitForAuditComplete(sessionId)
  const auditId = completed.id ?? start.audit_id
  if (!auditId) {
    throw new Error("Verification audit completed without an audit id.")
  }

  const scenarios = await AuditApiService.getAuditScenarios(auditId)
  const afterCategoryScores = extractCategoryScoresFromAudit(completed)
  const beforeCategoryScores = input.beforeCategoryScores || {}
  let results = buildHealVerificationResults({
    beforeSnapshots: input.beforeSnapshots,
    scenarios,
    beforeHealthScore: input.beforeHealthScore,
    afterHealthScore: completed.health_score,
    beforeCategoryScores,
    afterCategoryScores,
  })

  const healContextRows =
    input.healRows && input.healRows.length > 0
      ? input.healRows
      : Object.values(input.beforeSnapshots).map((snapshot) => ({
          scenario_id: snapshot.scenarioId,
          category: snapshot.category,
        }))

  if (healSelectionRequiresSiteDataLayerPush(healContextRows, input.scenarioIds || [])) {
    try {
      const scopedProjectData = await ensureProjectGoalsForAdobeHeal({
        projectId: input.projectId,
        auditCategories: input.auditCategories || [],
        scenarioIds: input.scenarioIds || [],
        rows: healContextRows,
        deployAllGoals: input.deployAllGoals === true,
      })
      const proof = await runAdobeHealRuntimeProof({
        projectId: input.projectId,
        projectData: scopedProjectData as Record<string, unknown>,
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
            `Analytics runtime proof unavailable (${proof.reason || "skipped"}).`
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

  updateHealRecordVerification(input.projectId, results, {
    beforeHealthScore: input.beforeHealthScore,
    verificationAuditId: auditId,
  })

  const overallDelta = computeHealthScoreDelta(
    input.beforeHealthScore,
    completed.health_score
  )

  return {
    beforeHealthScore: overallDelta.before,
    afterHealthScore: overallDelta.after,
    scoreDelta: overallDelta.delta,
    afterCategoryScores,
    verificationAuditId: auditId,
    rowResults: results,
  }
}

export function applyAdobeHealVerificationToAuditView(input: {
  audit: AnalyticsPresenceAudit
  scenarios: ReadonlyArray<AnalyticsPresenceScenario>
  rowResults: Record<string, HealVerificationResult>
  afterHealthScore?: number
  afterCategoryScores?: CategoryScoreMap
}): {
  audit: AnalyticsPresenceAudit
  scenarios: AnalyticsPresenceScenario[]
} {
  const updatedScenarios = input.scenarios.map((scenario) => ({ ...scenario }))

  Object.values(input.rowResults).forEach((result) => {
    const scenarioId = String(result.scenarioId || "").trim().toLowerCase()
    const url = String(result.url || "").trim().toLowerCase()
    const afterStatus = String(result.afterStatus || "").trim()
    if (!scenarioId || !afterStatus) return

    updatedScenarios.forEach((scenario, index) => {
      const sid = String(scenario.scenario_id || "").trim().toLowerCase()
      if (sid !== scenarioId) return
      const source = String(scenario.source_url || "").trim().toLowerCase()
      if (url && source && source !== url) return
      updatedScenarios[index] = { ...scenario, status: afterStatus }
    })
  })

  let audit: AnalyticsPresenceAudit = { ...input.audit }
  if (input.afterHealthScore != null) {
    audit = { ...audit, health_score: input.afterHealthScore }
  }

  if (input.afterCategoryScores && Object.keys(input.afterCategoryScores).length > 0) {
    audit = {
      ...audit,
      evidence_summary: {
        ...(audit.evidence_summary ?? {}),
        category_scores: {
          ...(audit.evidence_summary?.category_scores ?? {}),
          ...input.afterCategoryScores,
        },
      } as AnalyticsPresenceAudit["evidence_summary"],
    }
  }

  return { audit, scenarios: updatedScenarios }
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
      scenarioId: String(row?.scenario_id || "").trim(),
      status: String(row?.status || "").trim(),
      url,
      category: String(row?.category || "").trim() || undefined,
    }
  })
  return snapshots
}

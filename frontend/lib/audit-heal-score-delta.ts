import type { AnalyticsPresenceAudit } from "@/lib/audit-api"

export type CategoryScoreMap = Record<string, number>

export type HealthScoreDelta = {
  before?: number
  after?: number
  delta?: number
}

export type CategoryScoreDelta = {
  category: string
  before?: number
  after?: number
  delta?: number
}

function roundScore(value: number): number {
  return Math.round(value)
}

function normalizeCategoryScoreValue(value: unknown): number | undefined {
  if (typeof value === "number" && Number.isFinite(value)) {
    return roundScore(value <= 1 && value >= 0 ? value * 100 : value)
  }
  if (value && typeof value === "object") {
    const obj = value as { score_percentage?: number; score?: number }
    if (typeof obj.score_percentage === "number" && Number.isFinite(obj.score_percentage)) {
      return roundScore(obj.score_percentage)
    }
    if (typeof obj.score === "number" && Number.isFinite(obj.score)) {
      return roundScore(obj.score <= 1 && obj.score >= 0 ? obj.score * 100 : obj.score)
    }
  }
  return undefined
}

export function extractCategoryScoresFromAudit(
  audit?: AnalyticsPresenceAudit | null
): CategoryScoreMap {
  if (!audit) return {}

  const fromEvidence = audit.evidence_summary?.category_scores
  if (fromEvidence && typeof fromEvidence === "object") {
    return normalizeCategoryScoreMap(fromEvidence as Record<string, unknown>)
  }

  const fromTechnical = audit.technical_details?.category_breakdown
  if (fromTechnical && typeof fromTechnical === "object") {
    return normalizeCategoryScoreMap(fromTechnical as Record<string, unknown>)
  }

  return {}
}

export function normalizeCategoryScoreMap(
  raw: Record<string, unknown>
): CategoryScoreMap {
  const out: CategoryScoreMap = {}
  Object.entries(raw).forEach(([category, value]) => {
    const score = normalizeCategoryScoreValue(value)
    if (score != null) {
      out[category] = score
    }
  })
  return out
}

export function computeHealthScoreDelta(
  before?: number | null,
  after?: number | null
): HealthScoreDelta {
  if (before == null || after == null) {
    return {
      before: before ?? undefined,
      after: after ?? undefined,
    }
  }
  return {
    before: roundScore(before),
    after: roundScore(after),
    delta: roundScore(after) - roundScore(before),
  }
}

export function computeCategoryScoreDelta(
  category: string,
  beforeScores: CategoryScoreMap,
  afterScores: CategoryScoreMap
): CategoryScoreDelta {
  const before = beforeScores[category]
  const after = afterScores[category]
  if (before == null && after == null) {
    return { category }
  }
  const delta =
    before != null && after != null ? roundScore(after) - roundScore(before) : undefined
  return {
    category,
    before,
    after,
    delta,
  }
}

export function formatSignedDelta(delta?: number): string {
  if (delta == null || !Number.isFinite(delta)) return ""
  if (delta > 0) return `(+${delta})`
  if (delta < 0) return `(${delta})`
  return "(±0)"
}

export function formatHealthScoreDeltaLine(
  before?: number | null,
  after?: number | null
): string | null {
  const { before: b, after: a, delta } = computeHealthScoreDelta(before, after)
  if (b == null || a == null) return null
  return `Health score ${b} → ${a} ${formatSignedDelta(delta)}`.trim()
}

export function formatCategoryScoreDeltaLine(delta: CategoryScoreDelta): string | null {
  if (delta.before == null || delta.after == null) return null
  const shortCategory = delta.category.replace(/ Audit$/i, "")
  return `${shortCategory} ${delta.before} → ${delta.after} ${formatSignedDelta(delta.delta)}`.trim()
}

export function findCategoryScore(
  scores: CategoryScoreMap,
  category?: string
): number | undefined {
  const key = String(category || "").trim()
  if (!key) return undefined
  if (scores[key] != null) return scores[key]
  const lower = key.toLowerCase()
  const match = Object.entries(scores).find(
    ([name]) => name.toLowerCase() === lower
  )
  return match?.[1]
}

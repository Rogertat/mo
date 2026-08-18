/** Format audit elapsed time for Diagnosis On (e.g. 15 sec, 1 min 12 sec). */
export function formatAuditElapsedLabel(totalSeconds: number): string {
  const raw = Number(totalSeconds)
  const rounded = Math.round(raw)
  const secondsTotal = raw > 0 ? Math.max(1, rounded) : Math.max(0, rounded)
  if (secondsTotal < 60) {
    return `${secondsTotal} sec`
  }

  const hours = Math.floor(secondsTotal / 3600)
  const minutes = Math.floor((secondsTotal % 3600) / 60)
  const seconds = secondsTotal % 60
  const parts: string[] = []

  if (hours > 0) {
    parts.push(`${hours} hr`)
  }
  if (minutes > 0) {
    parts.push(`${minutes} min`)
  }
  if (seconds > 0) {
    parts.push(`${seconds} sec`)
  }
  if (parts.length === 0) {
    return "0 sec"
  }
  return parts.join(" ")
}

function parseIsoDate(value?: string | null): Date | null {
  if (!value) return null
  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value)
  const normalized = hasTimezone ? value : `${value}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

function secondsFromStage(stage?: {
  duration_seconds?: number | null
  duration_ms?: number | null
} | null): number | null {
  if (!stage) return null
  if (stage.duration_seconds != null && Number.isFinite(Number(stage.duration_seconds))) {
    return Number(stage.duration_seconds)
  }
  if (stage.duration_ms != null && Number.isFinite(Number(stage.duration_ms))) {
    return Number(stage.duration_ms) / 1000
  }
  return null
}

type AuditElapsedSource = {
  created_date?: string | null
  updated_date?: string | null
  last_progress_at?: string | null
  evidence_summary?: {
    scanning_time?: string | null
    duration_seconds?: number | null
  } | null
  performance_metrics?: {
    audit?: { duration_seconds?: number | null; duration_ms?: number | null } | null
    diagnosis?: { duration_seconds?: number | null; duration_ms?: number | null } | null
    total?: {
      duration_seconds?: number | null
      duration_ms?: number | null
      includes_auto_heal?: boolean
      started_at?: string | null
      ended_at?: string | null
    } | null
    workflow_started_at?: string | null
  } | null
  technical_details?: {
    run_audit_started_at?: string | null
    run_audit_finished_at?: string | null
    run_audit_last_progress_at?: string | null
    run_audit_moves?: Array<{ at?: string | null; ts?: string | null }> | null
  } | null
}

function stageSumSeconds(audit: AuditElapsedSource): number {
  const auditSec = secondsFromStage(audit.performance_metrics?.audit) ?? 0
  const diagnosisSec = secondsFromStage(audit.performance_metrics?.diagnosis) ?? 0
  return auditSec + diagnosisSec
}

function resolveFromPerformanceTotal(audit: AuditElapsedSource): number | null {
  const total = audit.performance_metrics?.total
  const fromTotal = secondsFromStage(total)
  if (fromTotal == null || fromTotal <= 0) return null
  // Prefer full-run total even when auto-heal was later appended — Diagnosis On is audit runtime.
  if (total?.includes_auto_heal === true) {
    const stageSum = stageSumSeconds(audit)
    if (stageSum > 0) return stageSum
  }
  return fromTotal
}

function resolveFromWallClock(audit: AuditElapsedSource): number | null {
  const start = parseIsoDate(
    audit.technical_details?.run_audit_started_at ??
      audit.performance_metrics?.total?.started_at ??
      audit.performance_metrics?.workflow_started_at ??
      audit.created_date
  )
  const end = parseIsoDate(
    audit.technical_details?.run_audit_finished_at ??
      audit.technical_details?.run_audit_last_progress_at ??
      audit.last_progress_at ??
      audit.updated_date ??
      audit.performance_metrics?.total?.ended_at
  )
  if (start && end && end.getTime() >= start.getTime()) {
    const delta = (end.getTime() - start.getTime()) / 1000
    return delta > 0 ? delta : 1
  }
  return null
}

function evidenceDurationSeconds(audit: AuditElapsedSource): number | null {
  const evidenceDuration = audit.evidence_summary?.duration_seconds
  if (evidenceDuration == null) return null
  if (!Number.isFinite(Number(evidenceDuration))) return null
  if (Number(evidenceDuration) <= 0) return null
  return Number(evidenceDuration)
}

function scanningTimeSeconds(audit: AuditElapsedSource): number | null {
  const scanningTime = String(audit.evidence_summary?.scanning_time ?? "").trim()
  if (!scanningTime) return null
  const parsed = parseScanningTimeToSeconds(scanningTime)
  if (parsed == null || parsed < 0) return null
  return parsed
}

function resolveFromRunAuditWallClock(audit: AuditElapsedSource): number | null {
  const technical = audit.technical_details
  if (!technical) return null

  let start = parseIsoDate(technical.run_audit_started_at)
  if (!start && Array.isArray(technical.run_audit_moves)) {
    for (const move of technical.run_audit_moves) {
      const parsed = parseIsoDate(move?.at ?? move?.ts ?? null)
      if (!parsed) continue
      if (!start || parsed.getTime() < start.getTime()) {
        start = parsed
      }
    }
  }
  if (!start) return null

  const end = parseIsoDate(
    technical.run_audit_finished_at ??
      technical.run_audit_last_progress_at ??
      audit.last_progress_at
  )
  if (!end || end.getTime() < start.getTime()) return null

  const delta = (end.getTime() - start.getTime()) / 1000
  return delta > 0 ? delta : 1
}

/**
 * Resolve audit elapsed seconds from performance metrics, evidence scanning_time,
 * or created/updated timestamps.
 *
 * Prefer wall-clock total (or diagnosis+audit), never the short setup-only audit stage alone.
 */
export function resolveAuditElapsedSeconds(
  audit: AuditElapsedSource | null | undefined
): number | null {
  if (!audit) return null

  const fromRunAudit = resolveFromRunAuditWallClock(audit)
  if (fromRunAudit != null) return fromRunAudit

  const fromEvidence = evidenceDurationSeconds(audit)
  if (fromEvidence != null) return fromEvidence

  const fromTotal = resolveFromPerformanceTotal(audit)
  if (fromTotal != null) return fromTotal

  const stageSum = stageSumSeconds(audit)
  if (stageSum > 0) return stageSum

  const fromScanning = scanningTimeSeconds(audit)
  if (fromScanning != null) return fromScanning

  return resolveFromWallClock(audit)
}

function parseCompactSecondsOnly(value: string): number | null {
  if (value.length < 2 || !value.endsWith("s")) return null
  const num = Number(value.slice(0, -1))
  return Number.isFinite(num) ? num : null
}

function durationUnitValue(token: string, unit: string): number | null {
  if (!token.endsWith(unit) || token.length < 2) return null
  const num = Number(token.slice(0, -unit.length))
  return Number.isFinite(num) ? num : null
}

/** Parse compact labels like "30s", "2m 15s", "1h 2m 5s". */
export function parseScanningTimeToSeconds(raw: string): number | null {
  const value = String(raw ?? "").trim().toLowerCase()
  if (!value) return null

  const secondsOnly = parseCompactSecondsOnly(value.replace(/\s{1,20}/g, ""))
  if (value.endsWith("s") && !value.includes("m") && !value.includes("h") && secondsOnly != null) {
    return secondsOnly
  }

  let hours = 0
  let minutes = 0
  let seconds = 0
  let seen = false
  for (const token of value.split(" ")) {
    if (!token) continue
    const h = durationUnitValue(token, "h")
    const m = durationUnitValue(token, "m")
    const s = durationUnitValue(token, "s")
    if (h != null) {
      hours = h
      seen = true
    } else if (m != null) {
      minutes = m
      seen = true
    } else if (s != null) {
      seconds = s
      seen = true
    }
  }
  if (!seen) return null
  return hours * 3600 + minutes * 60 + seconds
}

/** Format audit elapsed time for Diagnosis On (e.g. 30s, 2 mins 20 seconds, 2 hr 2 minutes 35 seconds). */
export function formatAuditElapsedLabel(totalSeconds: number): string {
  const secondsTotal = Math.max(0, Math.round(Number(totalSeconds) || 0))
  if (secondsTotal < 60) {
    return `${secondsTotal}s`
  }

  const hours = Math.floor(secondsTotal / 3600)
  const minutes = Math.floor((secondsTotal % 3600) / 60)
  const seconds = secondsTotal % 60
  const parts: string[] = []

  if (hours > 0) {
    parts.push(`${hours} hr`)
    if (minutes > 0) {
      parts.push(minutes === 1 ? "1 minute" : `${minutes} minutes`)
    }
    if (seconds > 0) {
      parts.push(seconds === 1 ? "1 second" : `${seconds} seconds`)
    }
    return parts.join(" ")
  }

  parts.push(minutes === 1 ? "1 min" : `${minutes} mins`)
  if (seconds > 0) {
    parts.push(seconds === 1 ? "1 second" : `${seconds} seconds`)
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

/**
 * Resolve audit elapsed seconds from performance metrics, evidence scanning_time,
 * or created/updated timestamps.
 *
 * Prefer wall-clock total (or diagnosis+audit), never the short setup-only audit stage alone.
 */
export function resolveAuditElapsedSeconds(audit: {
  created_date?: string | null
  updated_date?: string | null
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
    } | null
  } | null
} | null | undefined): number | null {
  if (!audit) return null

  const evidenceDuration = audit.evidence_summary?.duration_seconds
  if (evidenceDuration != null && Number.isFinite(Number(evidenceDuration)) && Number(evidenceDuration) > 0) {
    return Number(evidenceDuration)
  }

  const total = audit.performance_metrics?.total
  const fromTotal = secondsFromStage(total)
  // Prefer full-run total even when auto-heal was later appended — Diagnosis On is audit runtime.
  if (fromTotal != null && fromTotal > 0) {
    // If total includes auto-heal and diagnosis/audit stages exist, prefer stage sum when larger
    // enough to represent the audit itself; otherwise use total wall clock.
    if (total?.includes_auto_heal === true) {
      const auditSec = secondsFromStage(audit.performance_metrics?.audit) || 0
      const diagnosisSec = secondsFromStage(audit.performance_metrics?.diagnosis) || 0
      const stageSum = auditSec + diagnosisSec
      if (stageSum > 0) return stageSum
    }
    return fromTotal
  }

  const auditSec = secondsFromStage(audit.performance_metrics?.audit) || 0
  const diagnosisSec = secondsFromStage(audit.performance_metrics?.diagnosis) || 0
  const stageSum = auditSec + diagnosisSec
  if (stageSum > 0) return stageSum

  const scanningTime = String(audit.evidence_summary?.scanning_time || "").trim()
  if (scanningTime) {
    const parsed = parseScanningTimeToSeconds(scanningTime)
    // Ignore placeholder-looking tiny values only when we have no other source;
    // still accept genuine short scans.
    if (parsed != null && parsed >= 0) return parsed
  }

  const start = parseIsoDate(audit.created_date)
  const end = parseIsoDate(audit.updated_date)
  if (start && end && end.getTime() >= start.getTime()) {
    return (end.getTime() - start.getTime()) / 1000
  }

  return null
}

/** Parse compact labels like "30s", "2m 15s", "1h 2m 5s". */
export function parseScanningTimeToSeconds(raw: string): number | null {
  const value = String(raw || "").trim().toLowerCase()
  if (!value) return null
  if (/^\d+(\.\d+)?s$/.test(value)) {
    return Number(value.replace(/s$/, ""))
  }

  const hourMatch = value.match(/(\d+(?:\.\d+)?)\s*h(?:r|ours?)?/)
  const minMatch = value.match(/(\d+(?:\.\d+)?)\s*m(?:in(?:ute)?s?)?/)
  const secMatch = value.match(/(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?/)
  if (!hourMatch && !minMatch && !secMatch) return null

  const hours = hourMatch ? Number(hourMatch[1]) : 0
  const minutes = minMatch ? Number(minMatch[1]) : 0
  const seconds = secMatch ? Number(secMatch[1]) : 0
  if (![hours, minutes, seconds].every((n) => Number.isFinite(n))) return null
  return hours * 3600 + minutes * 60 + seconds
}

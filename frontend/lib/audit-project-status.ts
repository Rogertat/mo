/**
 * Maps DB overall_status on analytics presence audits to dashboard UI state.
 * Keep in sync with backend values (e.g. RUNNING, PASS, UNKNOWN).
 */

export function isRunningDbStatus(dbStatus: string | undefined | null): boolean {
  if (!dbStatus) return false
  const s = String(dbStatus).toUpperCase().replace(/-/g, "_").replace(/\s+/g, " ")
  return s === "RUNNING" || s === "IN_PROGRESS" || s === "IN PROGRESS"
}

/** Dashboard UI statuses that already have a persisted terminal audit row. */
export function isTerminalDashboardStatus(status: string | undefined | null): boolean {
  const normalized = String(status ?? "").trim()
  return (
    normalized === "Completed" ||
    normalized === "Failed" ||
    normalized === "Cancelled" ||
    normalized === "Canceled"
  )
}

export function getCleanStatus(dbStatus: string): string {
  if (!dbStatus) return "Yet to start"
  const status = dbStatus.toUpperCase().replace(/-/g, "_")
  if (status === "COMPLETED") return "Completed"
  if (status === "CANCELLED" || status === "CANCELED") return "Cancelled"
  if (status === "FAILED") return "Failed"
  if (status === "UNKNOWN")
    // Backend often stores UNKNOWN for legacy/partial rows; a row still means a run completed or exists.
    return "Completed"
  if (
    status === "FAIL" ||
    status === "WARN" ||
    status === "PASS" ||
    status === "POOR" ||
    status === "EXCELLENT" ||
    status === "GOOD" ||
    status === "FAIR" ||
    status === "CRITICAL"
  ) {
    return "Completed"
  }
  if (isRunningDbStatus(dbStatus)) return "In Progress"
  return "Yet to start"
}

function determineHealthScore(
  cleanStatus: string,
  latest: { health_score?: number } | null,
  audits: { overall_status?: string; health_score?: number }[],
  projectXdrStatus: number | undefined
): number | undefined {
  let healthScore: number | undefined = undefined

  if (cleanStatus === "Completed") {
    healthScore = latest?.health_score
  } else if (cleanStatus === "In Progress") {
    const completedAudit = audits.find((audit) => {
      const auditStatus = getCleanStatus(audit.overall_status ?? "")
      return auditStatus === "Completed"
    })
    if (completedAudit) {
      healthScore = completedAudit.health_score
    }
  }

  if (healthScore === undefined && cleanStatus !== "Yet to start" && cleanStatus !== "In Progress" && cleanStatus !== "Cancelled") {
    healthScore = projectXdrStatus
  }

  return healthScore
}

export function getAuditSessionId(
  cleanStatus: string,
  latest: { overall_status?: string; audit_session_id?: string } | null,
  audits: { overall_status?: string; audit_session_id?: string }[],
  _projectId: number
): string | undefined {
  if (cleanStatus === "In Progress") {
    if (latest?.audit_session_id) {
      return latest.audit_session_id
    }
    const runningAudit = audits.find((audit) => {
      const status = audit.overall_status?.toUpperCase()
      return (status === "RUNNING" || isRunningDbStatus(audit.overall_status)) && audit.audit_session_id
    })
    if (runningAudit?.audit_session_id) {
      return runningAudit.audit_session_id
    }
    return undefined
  }

  if (["Completed", "Failed", "Cancelled"].includes(cleanStatus) && latest?.audit_session_id) {
    return latest.audit_session_id
  }

  // Fallback: we have a stored session and the audit is not marked running (handles new/unknown status strings)
  if (latest?.audit_session_id && !isRunningDbStatus(latest.overall_status)) {
    return latest.audit_session_id
  }

  return undefined
}

/**
 * Resolves one project's dashboard fields from the latest DB audit row and full audit list.
 */
export function enrichProjectFromAudits(
  latest: { id?: number; overall_status?: string; audit_session_id?: string; health_score?: number } | null,
  audits: { overall_status?: string; audit_session_id?: string; health_score?: number }[],
  projectXdrStatus: number | undefined,
  projectId: number
): { cleanStatus: string; healthScore: number | undefined; auditSessionId: string | undefined } {
  if (!latest) {
    return { cleanStatus: "Yet to start", healthScore: undefined, auditSessionId: undefined }
  }

  let cleanStatus = getCleanStatus(latest.overall_status ?? "")

  if (cleanStatus === "Yet to start" && latest.audit_session_id) {
    const raw = String(latest.overall_status ?? "").trim()
    if (raw && !isRunningDbStatus(latest.overall_status)) {
      cleanStatus = "Completed"
    }
  }

  const healthScore = determineHealthScore(cleanStatus, latest, audits, projectXdrStatus)
  const auditSessionId = getAuditSessionId(cleanStatus, latest, audits, projectId)

  return { cleanStatus, healthScore, auditSessionId }
}

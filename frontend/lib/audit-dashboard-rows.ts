import { enrichProjectFromAudits } from "@/lib/audit-project-status"
import type { AnalyticsPresenceAudit, AuditDashboardProject, AuditType } from "@/lib/audit-api"
import { backendTypeToFrontend } from "@/lib/audit-multi-platform"

type DashboardAudit = AnalyticsPresenceAudit & {
  audit_type?: string
  analytics_tool?: string
  selected_tool?: string
  tool?: string
  created_at?: string
  updated_at?: string
  finished_at?: string
  started_at?: string
}

type DashboardRow = Record<string, unknown> & {
  audit_row_id?: string
  audit_group_id?: string
  is_multi_platform?: boolean
  latest_audit_types?: AuditType[]
  group_audit_session_ids?: string[]
}

export type BuildAuditDashboardRowsOptions = {
  /**
   * When true (default), emit at most one row per project — the latest audit run
   * or multi-platform group. Required so page_size maps 1:1 to visible table rows.
   */
  latestOnly?: boolean
}

function getAuditGroupKey(audit: DashboardAudit): string | null {
  const key = String(
    audit.audit_group_id ||
      audit.technical_details?.audit_group_id ||
      ""
  ).trim()
  return key || null
}

function resolveAuditType(
  audit: DashboardAudit,
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string>
): AuditType | "" {
  return (
    normalizeAuditType(
      audit.technical_details?.audit_type ||
        audit.audit_type ||
        audit.analytics_tool ||
        audit.selected_tool ||
        audit.tool
    ) ||
    normalizeAuditType(
      persistedAuditTypeBySession[String(audit.audit_session_id || "")]
    ) ||
    ""
  )
}

function auditRunTimestamp(audit: DashboardAudit, project: AuditDashboardProject): string | null {
  const value =
    audit.created_date ||
    audit.created_at ||
    audit.updated_at ||
    audit.finished_at ||
    audit.started_at ||
    project.created_date ||
    null
  return typeof value === "string" ? value : null
}

function runTimestampMs(audits: DashboardAudit[], project: AuditDashboardProject): number {
  let max = 0
  for (const audit of audits) {
    const ts = new Date(String(auditRunTimestamp(audit, project) || 0)).getTime()
    if (Number.isFinite(ts) && ts > max) max = ts
  }
  return max
}

function groupRowStatus(audits: DashboardAudit[]): string {
  const statuses = audits.map((audit) =>
    String(audit.overall_status || "").toUpperCase()
  )
  if (statuses.some((status) => status === "RUNNING" || status === "IN PROGRESS")) {
    return "In Progress"
  }
  if (statuses.some((status) => status === "CANCELLED" || status === "CANCELED")) {
    return "Cancelled"
  }
  if (statuses.every((status) => status === "FAILED")) {
    return "Failed"
  }
  const completedStatuses = new Set([
    "COMPLETED",
    "PASS",
    "WARN",
    "FAIL",
    "POOR",
    "EXCELLENT",
    "GOOD",
    "FAIR",
    "CRITICAL",
    "UNKNOWN",
  ])
  if (statuses.every((status) => completedStatuses.has(status))) {
    return "Completed"
  }
  return "In Progress"
}

function groupHealthScore(audits: DashboardAudit[]): number | undefined {
  const scores = audits
    .map((audit) => audit.health_score)
    .filter((score): score is number => typeof score === "number")
  if (scores.length === 0) return undefined
  return Math.min(...scores)
}

function buildSingleAuditRow(
  project: AuditDashboardProject,
  audit: DashboardAudit,
  index: number,
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string>
): DashboardRow {
  const audits: DashboardAudit[] = [audit]
  const xdrStatus = typeof project.xdr_status === "number" ? project.xdr_status : undefined
  const { cleanStatus, healthScore, auditSessionId } = enrichProjectFromAudits(
    audit,
    audits,
    xdrStatus,
    project.id
  )
  const runCreatedAt = auditRunTimestamp(audit, project)
  const resolvedAuditType = resolveAuditType(
    audit,
    normalizeAuditType,
    persistedAuditTypeBySession
  )

  return {
    ...project,
    latest_health_score: healthScore,
    latest_status: cleanStatus,
    latest_audit_session_id: auditSessionId || audit.audit_session_id,
    latest_audit_type: resolvedAuditType,
    latest_audit_types: resolvedAuditType ? [resolvedAuditType] : [],
    is_multi_platform: false,
    created_date: runCreatedAt || project.created_date,
    audit_run_created_at: runCreatedAt,
    audit_id: audit.id,
    audit_row_id: `project-${project.id}-audit-${audit.audit_session_id || audit.id || index}`,
  }
}

function buildGroupedAuditRow(
  project: AuditDashboardProject,
  groupId: string,
  audits: DashboardAudit[],
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string>
): DashboardRow {
  const sortedAudits = [...audits].sort((a, b) => {
    const aTime = new Date(String(auditRunTimestamp(a, project) || 0)).getTime()
    const bTime = new Date(String(auditRunTimestamp(b, project) || 0)).getTime()
    return bTime - aTime
  })
  const primary = sortedAudits[0]
  const xdrStatus = typeof project.xdr_status === "number" ? project.xdr_status : undefined
  const { auditSessionId } = enrichProjectFromAudits(
    primary,
    sortedAudits,
    xdrStatus,
    project.id
  )

  const platformTypes = Array.from(
    new Set(
      sortedAudits
        .map((audit) => {
          const resolved = resolveAuditType(
            audit,
            normalizeAuditType,
            persistedAuditTypeBySession
          )
          if (resolved) return resolved
          return backendTypeToFrontend(
            String(audit.technical_details?.audit_type || "launch")
          )
        })
        .filter(Boolean)
    )
  ) as AuditType[]

  const runCreatedAt = auditRunTimestamp(primary, project)
  const primaryType = platformTypes[0] || resolveAuditType(primary, normalizeAuditType, persistedAuditTypeBySession)

  return {
    ...project,
    latest_health_score: groupHealthScore(sortedAudits),
    latest_status: groupRowStatus(sortedAudits),
    latest_audit_session_id: auditSessionId || primary.audit_session_id,
    latest_audit_type: primaryType,
    latest_audit_types: platformTypes,
    audit_group_id: groupId,
    is_multi_platform: platformTypes.length > 1,
    group_audit_session_ids: sortedAudits
      .map((audit) => audit.audit_session_id)
      .filter((id): id is string => Boolean(id)),
    created_date: runCreatedAt || project.created_date,
    audit_run_created_at: runCreatedAt,
    audit_id: primary.id,
    audit_row_id: `project-${project.id}-group-${groupId}`,
  }
}

type CandidateRun = {
  kind: "single" | "group"
  groupId?: string
  audits: DashboardAudit[]
  timestampMs: number
}

function collectCandidateRuns(
  project: AuditDashboardProject,
  audits: DashboardAudit[]
): CandidateRun[] {
  const ungrouped: DashboardAudit[] = []
  const groups = new Map<string, DashboardAudit[]>()

  for (const audit of audits) {
    const groupKey = getAuditGroupKey(audit)
    if (groupKey) {
      const existing = groups.get(groupKey) || []
      existing.push(audit)
      groups.set(groupKey, existing)
    } else {
      ungrouped.push(audit)
    }
  }

  const candidates: CandidateRun[] = []

  for (const audit of ungrouped) {
    candidates.push({
      kind: "single",
      audits: [audit],
      timestampMs: runTimestampMs([audit], project),
    })
  }

  for (const [groupId, groupAudits] of groups.entries()) {
    candidates.push({
      kind: "group",
      groupId,
      audits: groupAudits,
      timestampMs: runTimestampMs(groupAudits, project),
    })
  }

  return candidates
}

function buildRowsForProject(
  project: AuditDashboardProject,
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string>,
  latestOnly: boolean
): DashboardRow[] {
  if (!project?.id) {
    return [project as DashboardRow]
  }

  const audits: DashboardAudit[] = Array.isArray(project.audits)
    ? (project.audits as DashboardAudit[])
    : []

  if (audits.length === 0) {
    return [
      {
        ...project,
        latest_status: "Yet to start",
        latest_health_score: undefined,
        latest_audit_session_id: undefined,
        audit_row_id: `project-${project.id}-no-audit`,
        audit_run_created_at: project.created_date || null,
        is_multi_platform: false,
      },
    ]
  }

  const candidates = collectCandidateRuns(project, audits)
  const selected = latestOnly
    ? [
        [...candidates].sort((a, b) => b.timestampMs - a.timestampMs)[0],
      ].filter(Boolean)
    : candidates

  const rows: DashboardRow[] = []
  for (const [index, candidate] of selected.entries()) {
    if (candidate.kind === "group" && candidate.groupId && candidate.audits.length > 1) {
      rows.push(
        buildGroupedAuditRow(
          project,
          candidate.groupId,
          candidate.audits,
          normalizeAuditType,
          persistedAuditTypeBySession
        )
      )
    } else if (candidate.kind === "group" && candidate.groupId && candidate.audits.length === 1) {
      rows.push(
        buildSingleAuditRow(
          project,
          candidate.audits[0],
          index,
          normalizeAuditType,
          persistedAuditTypeBySession
        )
      )
    } else {
      rows.push(
        buildSingleAuditRow(
          project,
          candidate.audits[0],
          index,
          normalizeAuditType,
          persistedAuditTypeBySession
        )
      )
    }
  }

  return rows
}

/**
 * Build Website Audit Results table rows from dashboard API projects.
 * Default `latestOnly: true` keeps one visible row per project so server
 * page_size maps directly to the number of main table rows.
 */
export function buildAuditDashboardRows(
  projects: AuditDashboardProject[],
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string> = {},
  options: BuildAuditDashboardRowsOptions = {}
): DashboardRow[] {
  const latestOnly = options.latestOnly !== false

  const projectRows = projects.flatMap((project) =>
    buildRowsForProject(
      project,
      normalizeAuditType,
      persistedAuditTypeBySession,
      latestOnly
    )
  )

  return projectRows.sort((a, b) => {
    const aTime = a.audit_run_created_at ? new Date(String(a.audit_run_created_at)).getTime() : 0
    const bTime = b.audit_run_created_at ? new Date(String(b.audit_run_created_at)).getTime() : 0
    return bTime - aTime
  })
}

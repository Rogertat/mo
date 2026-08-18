import { enrichProjectFromAudits, getCleanStatus } from "@/lib/audit-project-status"
import type { AnalyticsPresenceAudit, AuditDashboardProject, AuditType } from "@/lib/audit-api"
import { backendTypeToFrontend } from "@/lib/audit-multi-platform"
import { resolveAuditTypeFromTechnicalDetails } from "@/lib/audit-reaudit-dialog-types"
import { isScanType, scanTypeLabel, type ScanType } from "@/lib/scan-types"
import { asString, firstString } from "@/lib/as-string"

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
  audit_id?: number
  audit_group_id?: string
  is_multi_platform?: boolean
  latest_status?: string | null
  latest_audit_types?: AuditType[]
  latest_scan_type?: ScanType | null
  latest_scan_type_label?: string
  group_audit_session_ids?: string[]
  audits?: Array<{ id?: number; audit_session_id?: string }>
  /** True when technical_details marks a Beat/scheduler or schedule-linked run. */
  is_scheduled?: boolean
  latest_schedule_id?: number | string | null
  latest_enqueue_trigger?: string | null
  latest_execution_source?: string | null
  /** Domain / start URL shown under Website Name. */
  website_url?: string
  /** Total pages audited for the latest run (null when not yet audited). */
  url_count?: number | null
}

export type AuditDashboardTableRow = DashboardRow

type AuditProvenance = {
  is_scheduled: boolean
  latest_schedule_id: number | string | null
  latest_enqueue_trigger: string | null
  latest_execution_source: string | null
}

/** Read schedule / trigger provenance from persisted audit technical_details. */
export function resolveAuditProvenance(audit: DashboardAudit): AuditProvenance {
  const technical =
    audit.technical_details && typeof audit.technical_details === "object"
      ? (audit.technical_details as Record<string, unknown>)
      : {}
  const scheduleIdRaw = technical.schedule_id
  const scheduleId =
    typeof scheduleIdRaw === "number" || typeof scheduleIdRaw === "string"
      ? scheduleIdRaw
      : null
  const enqueueTrigger = asString(technical.enqueue_trigger).trim() || null
  const scheduledFlag = technical.scheduled === true || technical.scheduled === "true"
  const isScheduled =
    scheduledFlag ||
    Boolean(scheduleId) ||
    enqueueTrigger === "scheduled" ||
    enqueueTrigger === "run_now"
  let executionSource: string | null = null
  if (enqueueTrigger === "manual") executionSource = "UI"
  else if (enqueueTrigger === "scheduled" || enqueueTrigger === "run_now") {
    executionSource = "scheduler"
  } else if (isScheduled) {
    executionSource = "scheduler"
  }
  return {
    is_scheduled: isScheduled,
    latest_schedule_id: scheduleId,
    latest_enqueue_trigger: enqueueTrigger,
    latest_execution_source: executionSource,
  }
}

/** Resolve explicit scan type from persisted audit metadata. */
export function resolveAuditScanType(audit: DashboardAudit): ScanType | null {
  const technical = audit.technical_details
  if (technical && typeof technical === "object") {
    const raw = asString((technical as Record<string, unknown>).scan_type)
      .trim()
      .toLowerCase()
    if (isScanType(raw)) {
      return raw
    }
  }
  // Legacy runtime audits predate scan_type but used the Page/Deep orchestrator path.
  return "page_scan"
}

/** Audit ids to remove for a dashboard row (single run or multi-platform group). */
export function collectDashboardRowAuditIds(row: DashboardRow): number[] {
  const audits = Array.isArray(row.audits) ? row.audits : []

  if (
    row.is_multi_platform &&
    Array.isArray(row.group_audit_session_ids) &&
    row.group_audit_session_ids.length > 0
  ) {
    const sessions = new Set(row.group_audit_session_ids)
    const groupIds = audits
      .filter((audit) => audit.audit_session_id && sessions.has(audit.audit_session_id))
      .map((audit) => audit.id)
      .filter((id): id is number => typeof id === "number" && id > 0)
    if (groupIds.length > 0) return groupIds
  }

  if (typeof row.audit_id === "number" && row.audit_id > 0) {
    return [row.audit_id]
  }

  const fromAudits = audits
    .map((audit) => audit.id)
    .filter((id): id is number => typeof id === "number" && id > 0)
  return fromAudits.length === 1 ? fromAudits : []
}

/** Terminal dashboard rows with persisted audit ids can be deleted. */
export function canDeleteDashboardRow(row: DashboardRow, status: string): boolean {
  if (status === "In Progress" || status === "Yet to start") return false
  return collectDashboardRowAuditIds(row).length > 0
}

export function formatAuditScanTypeLabel(
  scanTypes: Array<ScanType | null | undefined>
): string {
  const labels = Array.from(
    new Set(
      scanTypes
        .filter((value): value is ScanType => Boolean(value))
        .map((value) => scanTypeLabel(value))
    )
  )
  return labels.length > 0 ? labels.join(", ") : "—"
}

function asNonNegativeInt(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value) && value >= 0) {
    return Math.floor(value)
  }
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value)
    if (Number.isFinite(parsed) && parsed >= 0) return Math.floor(parsed)
  }
  return null
}

function objectRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {}
}

function listLength(value: unknown): number | null {
  return Array.isArray(value) && value.length > 0 ? value.length : null
}

/** Primary website URL for a dashboard row (project domain, then audit URL). */
export function resolveDashboardWebsiteUrl(
  project: AuditDashboardProject,
  audit?: AnalyticsPresenceAudit | null
): string {
  return firstString(project.project_domain_url, project.url, audit?.url)
}

/**
 * Total pages audited for a Website Audit Results row.
 * Prefers persisted audited/declared counts, then requested URL list length.
 */
export function resolveAuditUrlCount(
  audit: AnalyticsPresenceAudit | null | undefined
): number | null {
  if (!audit) return null
  const technical = objectRecord(audit.technical_details)
  const evidence = objectRecord(audit.evidence_summary)
  const coverage = {
    ...objectRecord(evidence.coverage_summary),
    ...objectRecord(technical.coverage_summary),
  }
  const candidates = [
    evidence.audited_url_count,
    evidence.total_pages_scanned,
    evidence.total_urls,
    evidence.requested_pages,
    technical.audited_url_count,
    coverage.urls_declared,
    coverage.urls_checked,
    listLength(technical.requested_urls),
    technical.requested_url_count,
    technical.url_count,
    listLength(technical.successful_urls),
  ]
  for (const candidate of candidates) {
    const count = asNonNegativeInt(candidate)
    if (count != null && count > 0) return count
  }
  return asString(audit.url) ? 1 : null
}

function resolveGroupUrlCount(audits: DashboardAudit[]): number | null {
  let max: number | null = null
  for (const audit of audits) {
    const count = resolveAuditUrlCount(audit)
    if (count == null) continue
    if (max == null || count > max) max = count
  }
  return max
}

export type BuildAuditDashboardRowsOptions = {
  /**
   * When true (default), emit at most one row per project — the latest audit run
   * or multi-platform group. Required so page_size maps 1:1 to visible table rows.
   */
  latestOnly?: boolean
}

function getAuditGroupKey(audit: DashboardAudit): string | null {
  const key = firstString(audit.audit_group_id, audit.technical_details?.audit_group_id)
  return key ?? null
}

function resolveAuditType(
  audit: DashboardAudit,
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string>
): AuditType | "" {
  const fromTech = resolveAuditTypeFromTechnicalDetails(audit.technical_details)
  if (fromTech) return fromTech
  return (
    normalizeAuditType(
      audit.audit_type ??
        audit.analytics_tool ??
        audit.selected_tool ??
        audit.tool
    ) ||
    normalizeAuditType(
      persistedAuditTypeBySession[asString(audit.audit_session_id)]
    ) ||
    ""
  )
}

function auditRunTimestamp(audit: DashboardAudit, project: AuditDashboardProject): string | null {
  const value =
    audit.created_date ??
    audit.created_at ??
    audit.updated_at ??
    audit.finished_at ??
    audit.started_at ??
    project.created_date ??
    null
  return typeof value === "string" ? value : null
}

function runTimestampMs(audits: DashboardAudit[], project: AuditDashboardProject): number {
  let max = 0
  for (const audit of audits) {
    const ts = new Date(firstString(auditRunTimestamp(audit, project), 0)).getTime()
    if (Number.isFinite(ts) && ts > max) max = ts
  }
  return max
}

function groupRowStatus(audits: DashboardAudit[]): string {
  // Mirror backend _expand_dashboard_audit_runs: clean labels, never drop FAIL/FAILED.
  const statuses = audits.map((audit) => getCleanStatus(audit.overall_status ?? ""))
  if (statuses.some((status) => status === "In Progress")) {
    return "In Progress"
  }
  if (statuses.some((status) => status === "Cancelled")) {
    return "Cancelled"
  }
  if (statuses.some((status) => status === "Failed")) {
    return "Failed"
  }
  if (statuses.length > 0 && statuses.every((status) => status === "Completed")) {
    return "Completed"
  }
  return "In Progress"
}

function groupProvenance(audits: DashboardAudit[]): AuditProvenance {
  const provenances = audits.map(resolveAuditProvenance)
  const withSchedule = provenances.find((item) => item.latest_schedule_id != null)
  const withTrigger = provenances.find((item) => item.latest_enqueue_trigger)
  return {
    is_scheduled: provenances.some((item) => item.is_scheduled),
    latest_schedule_id: withSchedule?.latest_schedule_id ?? null,
    latest_enqueue_trigger: withTrigger?.latest_enqueue_trigger ?? null,
    latest_execution_source:
      provenances.find((item) => item.latest_execution_source)?.latest_execution_source ??
      null,
  }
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
  const resolvedScanType = resolveAuditScanType(audit)
  const provenance = resolveAuditProvenance(audit)

  return {
    ...project,
    latest_health_score: healthScore,
    latest_status: cleanStatus,
    latest_audit_session_id: auditSessionId ?? audit.audit_session_id,
    latest_audit_type: resolvedAuditType,
    latest_audit_types: resolvedAuditType ? [resolvedAuditType] : [],
    latest_scan_type: resolvedScanType,
    latest_scan_type_label: formatAuditScanTypeLabel([resolvedScanType]),
    is_multi_platform: false,
    is_scheduled: provenance.is_scheduled,
    latest_schedule_id: provenance.latest_schedule_id,
    latest_enqueue_trigger: provenance.latest_enqueue_trigger,
    latest_execution_source: provenance.latest_execution_source,
    created_date: runCreatedAt ?? project.created_date,
    audit_run_created_at: runCreatedAt,
    audit_id: audit.id,
    audit_row_id: `project-${project.id}-audit-${audit.audit_session_id ?? audit.id ?? index}`,
    website_url: resolveDashboardWebsiteUrl(project, audit),
    url_count: resolveAuditUrlCount(audit),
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
    const aTime = new Date(String(auditRunTimestamp(a, project) ?? 0)).getTime()
    const bTime = new Date(String(auditRunTimestamp(b, project) ?? 0)).getTime()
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
            asString(audit.technical_details?.audit_type) || "launch"
          )
        })
        .filter((platform): platform is AuditType => Boolean(platform))
    )
  )

  const runCreatedAt = auditRunTimestamp(primary, project)
  const primaryType = platformTypes[0] || resolveAuditType(primary, normalizeAuditType, persistedAuditTypeBySession)
  const scanTypes = sortedAudits.map(resolveAuditScanType)
  const primaryScanType = scanTypes[0] ?? null
  const provenance = groupProvenance(sortedAudits)

  return {
    ...project,
    latest_health_score: groupHealthScore(sortedAudits),
    latest_status: groupRowStatus(sortedAudits),
    latest_audit_session_id: auditSessionId ?? primary.audit_session_id,
    latest_audit_type: primaryType,
    latest_audit_types: platformTypes,
    latest_scan_type: primaryScanType,
    latest_scan_type_label: formatAuditScanTypeLabel(scanTypes),
    audit_group_id: groupId,
    is_multi_platform: platformTypes.length > 1,
    is_scheduled: provenance.is_scheduled,
    latest_schedule_id: provenance.latest_schedule_id,
    latest_enqueue_trigger: provenance.latest_enqueue_trigger,
    latest_execution_source: provenance.latest_execution_source,
    group_audit_session_ids: sortedAudits
      .map((audit) => audit.audit_session_id)
      .filter((id): id is string => Boolean(id)),
    created_date: runCreatedAt ?? project.created_date,
    audit_run_created_at: runCreatedAt,
    audit_id: primary.id,
    audit_row_id: `project-${project.id}-group-${groupId}`,
    website_url: resolveDashboardWebsiteUrl(project, primary),
    url_count: resolveGroupUrlCount(sortedAudits),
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
      const existing = groups.get(groupKey) ?? []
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
        latest_scan_type: null,
        latest_scan_type_label: "—",
        audit_row_id: `project-${project.id}-no-audit`,
        audit_run_created_at: project.created_date ?? null,
        is_multi_platform: false,
        website_url: resolveDashboardWebsiteUrl(project),
        url_count: null,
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
    const aTime = a.audit_run_created_at ? new Date(asString(a.audit_run_created_at)).getTime() : 0
    const bTime = b.audit_run_created_at ? new Date(asString(b.audit_run_created_at)).getTime() : 0
    return bTime - aTime
  })
}

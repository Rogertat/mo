import { enrichProjectFromAudits } from "@/lib/audit-project-status"
import type { AnalyticsPresenceAudit, AuditDashboardProject, AuditType } from "@/lib/audit-api"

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

export function buildAuditDashboardRows(
  projects: AuditDashboardProject[],
  normalizeAuditType: (value: unknown) => AuditType | "",
  persistedAuditTypeBySession: Record<string, string> = {}
): Record<string, unknown>[] {
  const projectRows = projects.flatMap((project) => {
    if (!project?.id) {
      return [project]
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
        },
      ]
    }

    return audits.map((audit, index) => {
      const xdrStatus =
        typeof project.xdr_status === "number" ? project.xdr_status : undefined
      const { cleanStatus, healthScore, auditSessionId } = enrichProjectFromAudits(
        audit,
        audits,
        xdrStatus,
        project.id
      )

      const runCreatedAt =
        audit.created_date ||
        audit.created_at ||
        audit.updated_at ||
        audit.finished_at ||
        audit.started_at ||
        project.created_date ||
        null

      const resolvedAuditType =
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

      return {
        ...project,
        latest_health_score: healthScore,
        latest_status: cleanStatus,
        latest_audit_session_id: auditSessionId || audit.audit_session_id,
        latest_audit_type: resolvedAuditType,
        created_date: runCreatedAt || project.created_date,
        audit_run_created_at: runCreatedAt,
        audit_id: audit.id,
        audit_row_id: `project-${project.id}-audit-${audit.audit_session_id || audit.id || index}`,
      }
    })
  })

  return projectRows.sort((a, b) => {
    const aTime = a.audit_run_created_at ? new Date(String(a.audit_run_created_at)).getTime() : 0
    const bTime = b.audit_run_created_at ? new Date(String(b.audit_run_created_at)).getTime() : 0
    return bTime - aTime
  })
}

from pathlib import Path

path = Path("frontend/e2e/audit.spec.ts")
text = path.read_text(encoding="utf-8")
marker = "  const sessionAudit = (sessionId: string) => {"
idx = text.find(marker)
assert idx > 0, "sessionAudit not found"
end = text.find("  const filterProjects = (url: URL) => {", idx)
assert end > idx, "filterProjects not found"

helpers = r'''  const auditPayloadFromRuntime = (
    sessionId: string,
    hit: Record<string, unknown>,
    project: { id: number; project_domain_url?: string },
    rt: ReturnType<typeof ensureRuntime>
  ) => ({
    ...hit,
    overall_status: rt.overall_status,
    status: rt.overall_status === "PASS" ? "COMPLETED" : rt.overall_status,
    project_id: project.id,
    url: project.project_domain_url,
    evidence_summary: {
      total_pages_scanned: 2,
      completed_urls: rt.overall_status === "PASS" ? 2 : 1,
      total_urls: 2,
      scanning_time: "1s",
      total_issues_found: 0,
    },
    technical_details: hit.technical_details || { audit_type: "gtm" },
  })

  const activeSessionAudit = (
    sessionId: string,
    rt: ReturnType<typeof ensureRuntime>
  ) => {
    if (options.activeSession?.auditSessionId === sessionId) {
      return {
        id: options.activeSession.auditId ?? 1003,
        audit_session_id: sessionId,
        project_id: options.activeSession.projectId ?? 103,
        url: "https://running.example.com/",
        overall_status: rt.overall_status,
        status: rt.overall_status === "PASS" ? "COMPLETED" : rt.overall_status,
        health_score: rt.overall_status === "PASS" ? 80 : 0,
        evidence_summary: {
          total_pages_scanned: 2,
          completed_urls: 1,
          total_urls: 2,
        },
        technical_details: { audit_type: "gtm", scan_type: "page_scan" },
      }
    }
    const slots = options.activeSession?.sessions
    if (!slots) return null
    for (const [platform, slot] of Object.entries(slots)) {
      if (slot.sessionId !== sessionId) continue
      return {
        id: slot.auditId ?? 2000,
        audit_session_id: sessionId,
        audit_group_id: options.activeSession?.auditGroupId,
        project_id: options.activeSession?.projectId ?? 101,
        url: "https://completed.example.com/",
        overall_status: rt.overall_status,
        status: rt.overall_status === "PASS" ? "COMPLETED" : rt.overall_status,
        health_score: rt.overall_status === "PASS" ? 80 : 0,
        technical_details: {
          audit_type: platform === "adobe_launch" ? "launch" : platform,
          scan_type: "tag_scan",
          audit_group_id: options.activeSession?.auditGroupId,
        },
      }
    }
    return null
  }

  const sessionAudit = (sessionId: string) => {
    const rt = ensureRuntime(sessionId)
    for (const p of state.projects) {
      const hit = p.audits.find((a) => a.audit_session_id === sessionId)
      if (hit) {
        return auditPayloadFromRuntime(
          sessionId,
          hit as Record<string, unknown>,
          p,
          rt
        )
      }
    }
    return activeSessionAudit(sessionId, rt)
  }

'''

path.write_text(text[:idx] + helpers + text[end:], encoding="utf-8")
print("OK sessionAudit")

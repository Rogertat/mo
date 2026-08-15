"""Patch audit.spec.ts installAuditMocks apiHandler to use dispatchMockRoutes."""
from pathlib import Path

path = Path("frontend/e2e/audit.spec.ts")
src = path.read_text(encoding="utf-8")

if "mock-route-dispatch" not in src:
    src = src.replace(
        'import { mockVendorApis } from "./fixtures/vendor-api"\n',
        'import { mockVendorApis } from "./fixtures/vendor-api"\n'
        'import {\n'
        "  dispatchMockRoutes,\n"
        "  type MockRouteHandler,\n"
        '} from "./fixtures/mock-route-dispatch"\n',
    )

old_filter = '''  const filterProjects = (url: URL) => {
    let list = dashboardProjects()
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase()
    const status = (url.searchParams.get("status") ?? "").trim().toLowerCase()
    const actionNeeded = url.searchParams.get("action_needed") === "true"

    if (q) {
      list = list.filter(
        (p) =>
          p.title.toLowerCase().includes(q) ||
          p.project_domain_url.toLowerCase().includes(q)
      )
    }
    if (actionNeeded) {
      list = list.filter((p) => rowStatus(p) === "Completed" && Number(p.audits[0]?.health_score ?? 100) < 70)
    } else if (status && status !== "all" && status !== "all-status") {
      if (status === "completed") list = list.filter((p) => rowStatus(p) === "Completed")
      else if (status === "yet-to-start") list = list.filter((p) => rowStatus(p) === "Yet to start")
      else if (status === "cancelled") list = list.filter((p) => rowStatus(p) === "Cancelled")
    }
    return list
  }'''

new_filter = '''  const STATUS_FILTERS: Record<string, string> = {
    completed: "Completed",
    "yet-to-start": "Yet to start",
    cancelled: "Cancelled",
  }

  const filterProjects = (url: URL) => {
    let list = dashboardProjects()
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase()
    const status = (url.searchParams.get("status") ?? "").trim().toLowerCase()
    const actionNeeded = url.searchParams.get("action_needed") === "true"

    if (q) {
      list = list.filter(
        (p) =>
          p.title.toLowerCase().includes(q) ||
          p.project_domain_url.toLowerCase().includes(q)
      )
    }
    if (actionNeeded) {
      return list.filter(
        (p) =>
          rowStatus(p) === "Completed" && Number(p.audits[0]?.health_score ?? 100) < 70
      )
    }
    const wanted = STATUS_FILTERS[status]
    if (!wanted) return list
    return list.filter((p) => rowStatus(p) === wanted)
  }'''

if old_filter not in src:
    raise SystemExit("filterProjects block not found")
src = src.replace(old_filter, new_filter, 1)

# Replace first apiHandler (installAuditMocks) — ends before first page.route block after it
marker_start = "  const apiHandler = async (route: Route) => {\n    const req = route.request()"
idx = src.find(marker_start)
if idx < 0:
    raise SystemExit("apiHandler start not found")
route_mark = '  await page.route("http://localhost:8000/api/**", apiHandler)'
idx_end = src.find(route_mark, idx)
if idx_end < 0:
    raise SystemExit("apiHandler end not found")

new_api = r'''  const startMultiPlatformRun = (
    project: (typeof state.projects)[number] | undefined,
    auditTypes: string[],
    body: Record<string, unknown>
  ) => {
    const groupId = `group-e2e-${state.runCalls}`
    const platforms = auditTypes.map((auditType, index) => {
      const sessionId = `sess-new-${auditType}-${Date.now()}-${index}`
      const auditId = 9100 + state.runCalls * 10 + index
      return {
        audit_type: auditType,
        audit_session_id: sessionId,
        audit_id: auditId,
        status: "RUNNING",
      }
    })
    if (project) {
      project.audits = platforms.map((slot) => ({
        id: slot.audit_id,
        audit_session_id: slot.audit_session_id,
        audit_group_id: groupId,
        overall_status: "RUNNING",
        status: "RUNNING",
        health_score: 0,
        created_date: new Date().toISOString(),
        technical_details: {
          audit_type: slot.audit_type,
          scan_type: body.scan_type ?? "tag_scan",
          audit_group_id: groupId,
        },
      }))
    }
    return { groupId, platforms }
  }

  const startSinglePlatformRun = (
    project: (typeof state.projects)[number] | undefined,
    auditTypes: string[],
    body: Record<string, unknown>,
    projectId: number
  ) => {
    const sessionId = `sess-new-${Date.now()}`
    const auditId = 9000 + state.runCalls
    if (project) {
      project.audits = [
        {
          id: auditId,
          audit_session_id: sessionId,
          overall_status: "RUNNING",
          status: "RUNNING",
          health_score: 0,
          created_date: new Date().toISOString(),
          technical_details: {
            audit_type: auditTypes[0] ?? "launch",
            scan_type: body.scan_type ?? "tag_scan",
          },
        },
      ]
    }
    return { sessionId, auditId, projectId }
  }

  const resolveRunAuditTypes = (body: Record<string, unknown>): string[] => {
    if (Array.isArray(body.audit_types)) return body.audit_types as string[]
    if (body.audit_type) return [asString(body.audit_type)]
    return ["launch"]
  }

  const handlers: MockRouteHandler[] = [
    async ({ route, path }) => {
      if (!(path.includes(".") && !path.includes("/api/"))) return false
      await route.continue()
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/diagnosis/capabilities") && method === "GET")) return false
      await fulfill(route, {
        supported_interaction_keys: ["page_load", "click", "form_submit"],
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/audit/interaction-filters") && method === "GET")) return false
      await fulfill(route, INTERACTION_FILTERS_PAYLOAD)
      return true
    },
    async ({ route, path, method, url }) => {
      if (!(path.includes("/analytics-presence-audit/dashboard") && method === "GET")) {
        return false
      }
      state.dashboardCalls += 1
      state.lastDashboardQuery = url.search
      const list = filterProjects(url)
      const allDash = dashboardProjects()
      await fulfill(route, {
        count: list.length,
        total_records: list.length,
        total_pages: 1,
        page: 1,
        page_size: Number(url.searchParams.get("page_size") ?? 10),
        projects: list,
        summary: {
          completed: allDash.filter((p) => rowStatus(p) === "Completed").length,
          completed_this_month: 1,
          yet_to_start: allDash.filter((p) => rowStatus(p) === "Yet to start").length,
          cancelled: allDash.filter((p) => rowStatus(p) === "Cancelled").length,
          cancelled_this_quarter: 1,
          action_needed: 0,
        },
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/cancel$/.test(path) && method === "POST")) {
        return false
      }
      const sessionId = path.split("/").slice(-2)[0]
      state.cancelCalls.push(sessionId)
      const rt = ensureRuntime(sessionId)
      rt.overall_status = "CANCELLED"
      rt.pages_needing_retry = 0
      for (const p of state.projects) {
        for (const a of p.audits) {
          if (a.audit_session_id === sessionId) {
            a.overall_status = "CANCELLED"
            a.status = "CANCELLED"
          }
        }
      }
      await fulfill(route, {
        audit_session_id: sessionId,
        status: "CANCELLED",
        message: "cancelled",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (
        !(/\/analytics-presence-audit\/[^/]+\/retry-failed-pages$/.test(path) &&
          method === "POST")
      ) {
        return false
      }
      const sessionId = path.split("/").slice(-2)[0]
      state.retryCalls.push(sessionId)
      const rt = ensureRuntime(sessionId)
      const count = Math.max(1, rt.pages_needing_retry ?? options.pagesNeedingRetry ?? 1)
      rt.pages_needing_retry = 0
      await fulfill(route, {
        audit_session_id: sessionId,
        status: "ok",
        message: "requeued",
        count,
        requeued: Array.from({ length: count }, (_, i) => `https://example.com/p${i + 1}`),
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/by-group/") && method === "GET")) {
        return false
      }
      const groupId = decodeURIComponent(path.split("/").pop() ?? "")
      const platforms: Array<Record<string, unknown>> = []
      for (const p of state.projects) {
        for (const a of p.audits) {
          const td = a.technical_details as { audit_group_id?: string; audit_type?: string } | undefined
          if (asString(a.audit_group_id) === groupId || asString(td?.audit_group_id) === groupId) {
            platforms.push({
              audit_type: td?.audit_type ?? "launch",
              audit_session_id: a.audit_session_id,
              audit_id: a.id,
              status: a.overall_status,
            })
          }
        }
      }
      await fulfill(route, {
        audit_group_id: groupId,
        project_id: options.activeSession?.projectId ?? 101,
        platforms,
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/(status|logs)$/.test(path) && method === "GET")) {
        return false
      }
      const sessionId = path.split("/").slice(-2)[0]
      const rt = advanceRuntime(sessionId)
      const audit = sessionAudit(sessionId)
      if (path.endsWith("/logs")) {
        await fulfill(route, {
          logs: [
            {
              message: rt.overall_status === "PASS" ? "Audit complete" : "Scanning pages…",
              timestamp: new Date().toISOString(),
            },
          ],
        })
        return true
      }
      const finished = rt.overall_status === "PASS" || rt.overall_status === "CANCELLED"
      let status = "RUNNING"
      if (finished) {
        status = rt.overall_status === "PASS" ? "COMPLETED" : "CANCELLED"
      }
      await fulfill(route, {
        audit_session_id: sessionId,
        status,
        progress_percentage: finished ? 100 : 42,
        progress: finished ? 100 : 42,
        current_activity: finished ? "Completed" : "Checking pages",
        stage_label: finished ? "Completed" : "Auditing",
        pages_needing_retry: rt.pages_needing_retry,
        urls_failed: rt.pages_needing_retry,
        total_urls: 3,
        completed_urls: finished ? 3 : 1,
        notes: "e2e progress",
        overall_status: audit?.overall_status ?? rt.overall_status,
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
      const auditIdMatch = path.match(/\/analytics-presence-audit\/(\d+)\/scenarios/)
      const auditId = auditIdMatch ? Number(auditIdMatch[1]) : 0
      await fulfill(route, [
        {
          id: 1,
          audit_id: auditId || 1003,
          scenario_id: "page_load",
          scenario_title: "Page Load",
          category: "Interaction Tracking Audit",
          status: "PASS",
          url: "https://running.example.com/",
          evidence: {},
          recommendation: "",
        },
      ])
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) return false
      const id = Number(path.split("/").pop())
      for (const p of state.projects) {
        const hit = p.audits.find((a) => Number(a.id) === id)
        if (hit) {
          await fulfill(route, { ...hit, project_id: p.id, url: p.project_domain_url })
          return true
        }
      }
      await fulfill(route, { detail: "not found" }, 404)
      return true
    },
    async ({ route, path, method, request }) => {
      if (!(path.includes("/analytics-presence-audit/run") && method === "POST")) return false
      state.runCalls += 1
      state.lastRunBody = request.postDataJSON()
      if (options.runFail) {
        await fulfill(route, { detail: "Failed to start audit" }, 500)
        return true
      }
      const body = (state.lastRunBody ?? {}) as Record<string, unknown>
      const projectId = Number(body.project_id || 102)
      const auditTypes = resolveRunAuditTypes(body)
      const project = state.projects.find((p) => p.id === projectId)
      if (auditTypes.length > 1) {
        const { groupId, platforms } = startMultiPlatformRun(project, auditTypes, body)
        await fulfill(route, {
          audit_group_id: groupId,
          platforms,
          message: "Multi-platform audit started",
        })
        return true
      }
      const started = startSinglePlatformRun(project, auditTypes, body, projectId)
      await fulfill(route, {
        audit_id: started.auditId,
        audit_session_id: started.sessionId,
        status: "RUNNING",
        project_id: started.projectId,
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/projects\/\d+\/analytics-presence-audits/.test(path) && method === "GET")) {
        return false
      }
      const id = Number(path.match(/\/projects\/(\d+)\//)?.[1])
      const project = state.projects.find((p) => p.id === id)
      await fulfill(route, {
        project_id: id,
        project_name: project?.title ?? "Unknown",
        count: project?.audits.length ?? 0,
        audits: project?.audits ?? [],
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/?]+$/.test(path) && method === "GET")) return false
      const sessionId = path.split("/").pop() ?? ""
      advanceRuntime(sessionId)
      const audit = sessionAudit(sessionId)
      if (!audit) {
        await fulfill(route, { detail: "not found" }, 404)
        return true
      }
      await fulfill(route, audit)
      return true
    },
    async ({ route, path, method, request }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "PUT")) return false
      state.updateProjectCalls += 1
      if (options.conflictOnUpdate) {
        await fulfill(
          route,
          {
            detail:
              "A project with this url and analytics tool already exists (project_id=555).",
          },
          409
        )
        return true
      }
      const id = Number(path.split("/").pop())
      const body = request.postDataJSON() as Record<string, unknown>
      const project = state.projects.find((p) => p.id === id)
      if (project && (body?.project_analytics_tool || body?.analytics_tool)) {
        project.project_analytics_tool = firstString(
          body.project_analytics_tool,
          body.analytics_tool
        )
      }
      await fulfill(route, { id, ...(project ?? {}), ...(body ?? {}) })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "GET")) return false
      const id = Number(path.split("/").pop())
      const project = state.projects.find((p) => p.id === id)
      await fulfill(route, project || { id })
      return true
    },
    async ({ route, path, method }) => {
      if (!((path === "/api/projects" || path.endsWith("/projects")) && method === "GET")) {
        return false
      }
      await fulfill(route, {
        projects: state.projects,
        count: state.projects.length,
        page: 1,
        page_size: state.projects.length,
        total_pages: 1,
      })
      return true
    },
    async ({ route, path }) => {
      if (!path.includes("/heal/interaction-mappings")) return false
      await fulfill(route, {
        issue_type_to_interaction: {},
        path_roots_by_interaction: {},
      })
      return true
    },
    async ({ route, path }) => {
      if (!(path.includes("/login") || path.includes("/me") || path.includes("/users/me"))) {
        return false
      }
      await fulfill(route, {
        access_token: "unused",
        user: {
          id: 1,
          name: "E2E Admin",
          email: "e2e.admin@example.com",
          role: options.role ?? "admin",
        },
      })
      return true
    },
  ]

  const apiHandler = async (route: Route) => {
    if (await dispatchMockRoutes(route, handlers)) return
    await fulfill(route, { ok: true })
  }

'''

src = src[:idx] + new_api + src[idx_end:]
path.write_text(src, encoding="utf-8")
print("patched installAuditMocks apiHandler")

import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import {
  dispatchMockRoutes,
  type MockRouteHandler,
} from "./fixtures/mock-route-dispatch"
import { asString, firstString } from "@/lib/as-string"

/**
 * Domain 04 — Audit `/audit` (sections A Dashboard + B Start wizard).
 * Mocks backend HTTP; no live CDP / vendor calls.
 */

type AuditMockOptions = {
  role?: "admin" | "editor" | "viewer"
  runFail?: boolean
  /** PUT /projects/:id returns 409 duplicate domain+tool conflict. */
  conflictOnUpdate?: boolean
  /**
   * Add a dashboard-only row whose title is missing from GET /projects so
   * Audit falls through to Project Selection.
   */
  orphanDashboardRow?: boolean
  /** Progress status reports pages needing retry until retry is posted. */
  pagesNeedingRetry?: number
  /** After this many status/session polls, flip session(s) to PASS/COMPLETED. */
  completeAfterPolls?: number
  /** Seed active session restore before first navigation. */
  activeSession?: {
    auditSessionId: string
    auditId?: number
    projectId?: number
    overall_status?: string
    auditGroupId?: string
    auditType?: string
    auditDepth?: string
    sessions?: Record<string, { sessionId: string; auditId?: number | null }>
    activePlatform?: string
  }
}

type ActiveSessionSeed = NonNullable<AuditMockOptions["activeSession"]>

const ORPHAN_DASHBOARD_PROJECT: ProjectFixture = {
  id: 199,
  title: "Picker Only Site",
  project_name: "Picker Only Site",
  project_domain_url: "https://picker-only.example.com/",
  project_url: "https://picker-only.example.com/",
  project_analytics_tool: "Adobe Analytics",
  project_detected_tools: "Adobe Analytics",
  created_date: "2026-07-05T10:00:00+00:00",
  audits: [],
}

const INTERACTION_FILTERS_PAYLOAD = {
  filter_keys: [
    {
      key: "page_load",
      label: "Page Load",
      taxonomy_category_key: "navigation",
      taxonomy_category_label: "Navigation",
      taxonomy_category_sort_order: 1,
      is_active: true,
      sort_order: 1,
    },
    {
      key: "click",
      label: "Click",
      taxonomy_category_key: "engagement",
      taxonomy_category_label: "Engagement",
      taxonomy_category_sort_order: 2,
      is_active: true,
      sort_order: 1,
    },
    {
      key: "form_submit",
      label: "Form Submit",
      taxonomy_category_key: "forms",
      taxonomy_category_label: "Forms",
      taxonomy_category_sort_order: 3,
      is_active: true,
      sort_order: 1,
    },
  ],
}

const AUDIT_SCOPE_TIERS = [
  { key: "tier_1", name: "Tier 1" },
  { key: "tier_2", name: "Tier 2" },
  { key: "tier_3", name: "Tier 3" },
  { key: "not_applicable", name: "Non Relevant" },
]

const AUDIT_SCOPE_BY_TIER: Record<string, string[]> = {
  tier_1: ["page_load", "click"],
  tier_2: ["form_submit"],
  tier_3: ["scroll"],
  not_applicable: ["hover"],
}

type ProjectFixture = {
  id: number
  title: string
  project_name: string
  project_domain_url: string
  project_url: string
  project_analytics_tool: string
  project_detected_tools: string
  created_date: string
  audits: Array<Record<string, unknown>>
}

const PROJECTS: ProjectFixture[] = [
  {
    id: 101,
    title: "Completed Site",
    project_name: "Completed Site",
    project_domain_url: "https://completed.example.com/",
    project_url: "https://completed.example.com/",
    project_analytics_tool: "Adobe Analytics",
    project_detected_tools: "Adobe Analytics, Google Tag Manager",
    created_date: "2026-07-01T10:00:00+00:00",
    audits: [
      {
        id: 1001,
        audit_session_id: "sess-completed-101",
        overall_status: "PASS",
        status: "COMPLETED",
        health_score: 88,
        created_date: "2026-07-20T10:00:00+00:00",
        technical_details: { audit_type: "launch", scan_type: "tag_scan" },
      },
    ],
  },
  {
    id: 102,
    title: "Yet To Start Site",
    project_name: "Yet To Start Site",
    project_domain_url: "https://fresh.example.com/",
    project_url: "https://fresh.example.com/",
    project_analytics_tool: "Adobe Analytics",
    project_detected_tools: "Adobe Analytics",
    created_date: "2026-07-02T10:00:00+00:00",
    audits: [],
  },
  {
    id: 103,
    title: "Running Site",
    project_name: "Running Site",
    project_domain_url: "https://running.example.com/",
    project_url: "https://running.example.com/",
    project_analytics_tool: "Google Tag Manager",
    project_detected_tools: "Google Tag Manager",
    created_date: "2026-07-03T10:00:00+00:00",
    audits: [
      {
        id: 1003,
        audit_session_id: "sess-running-103",
        overall_status: "RUNNING",
        status: "RUNNING",
        health_score: 0,
        created_date: "2026-08-04T10:00:00+00:00",
        technical_details: { audit_type: "gtm", scan_type: "page_scan" },
      },
    ],
  },
  {
    id: 104,
    title: "Cancelled Site",
    project_name: "Cancelled Site",
    project_domain_url: "https://cancelled.example.com/",
    project_url: "https://cancelled.example.com/",
    project_analytics_tool: "Adobe Analytics",
    project_detected_tools: "Adobe Analytics",
    created_date: "2026-07-04T10:00:00+00:00",
    audits: [
      {
        id: 1004,
        audit_session_id: "sess-cancelled-104",
        overall_status: "CANCELLED",
        status: "CANCELLED",
        health_score: 0,
        created_date: "2026-07-15T10:00:00+00:00",
        technical_details: { audit_type: "launch", scan_type: "deep_scan" },
      },
    ],
  },
]

function rowStatus(project: ProjectFixture): string {
  const latest = project.audits[0]
  if (!latest) return "Yet to start"
  const s = asString(latest.overall_status).toUpperCase()
  if (s === "RUNNING" || s === "IN PROGRESS") return "In Progress"
  if (s === "CANCELLED" || s === "CANCELED") return "Cancelled"
  if (["PASS", "POOR", "WARN", "FAIL", "COMPLETED", "GOOD", "EXCELLENT"].includes(s)) {
    return "Completed"
  }
  return "Yet to start"
}

async function seedAuth(page: Page, role: "admin" | "editor" | "viewer" = "admin") {
  const email = role === "viewer" ? "e2e.viewer@example.com" : TEST_USER.email
  const token = buildTestJwt({ role, email, sub: role === "viewer" ? "2" : "1" })
  const user = {
    ...TEST_USER,
    id: role === "viewer" ? 2 : 1,
    role,
    email,
    name: role === "viewer" ? "E2E Viewer" : TEST_USER.name,
  }
  await page.addInitScript(
    ({ authToken, userData, activeSession }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
      if (activeSession) {
        sessionStorage.setItem(
          "xelera:active_analytics_presence_audit",
          JSON.stringify({
            auditSessionId: activeSession.auditSessionId,
            auditId: activeSession.auditId ?? 1003,
            projectId: activeSession.projectId ?? 103,
            auditDepth: "10",
            auditType: "gtm",
          })
        )
      }
    },
    {
      authToken: token,
      userData: user,
      activeSession: null as AuditMockOptions["activeSession"] | null,
    }
  )
}

async function seedAuthWithActiveSession(
  page: Page,
  activeSession: ActiveSessionSeed,
  role: "admin" | "editor" | "viewer" = "admin"
) {
  const email = role === "viewer" ? "e2e.viewer@example.com" : TEST_USER.email
  const token = buildTestJwt({ role, email, sub: role === "viewer" ? "2" : "1" })
  const user = {
    ...TEST_USER,
    id: role === "viewer" ? 2 : 1,
    role,
    email,
    name: role === "viewer" ? "E2E Viewer" : TEST_USER.name,
  }
  await page.addInitScript(
    ({ authToken, userData, session }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
      sessionStorage.setItem(
        "xelera:active_analytics_presence_audit",
        JSON.stringify({
          auditSessionId: session.auditSessionId,
          auditId: session.auditId ?? 1003,
          projectId: session.projectId ?? 103,
          auditDepth: session.auditDepth ?? "10",
          auditType: session.auditType ?? "gtm",
          auditGroupId: session.auditGroupId,
          sessions: session.sessions,
          activePlatform: session.activePlatform,
        })
      )
    },
    { authToken: token, userData: user, session: activeSession }
  )
}

async function fulfill(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

async function installAuditMocks(page: Page, options: AuditMockOptions = {}) {
  await mockVendorApis(page)

  const state = {
    projects: structuredClone(PROJECTS),
    runCalls: 0,
    cancelCalls: [] as string[],
    retryCalls: [] as string[],
    lastRunBody: null as unknown,
    updateProjectCalls: 0,
    dashboardCalls: 0,
    lastDashboardQuery: "" as string,
  }

  type RuntimeSession = {
    overall_status: string
    pages_needing_retry: number
    polls: number
  }
  const runtimeBySession: Record<string, RuntimeSession> = {}

  const ensureRuntime = (sessionId: string): RuntimeSession => {
    if (!runtimeBySession[sessionId]) {
      runtimeBySession[sessionId] = {
        overall_status: "RUNNING",
        pages_needing_retry: options.pagesNeedingRetry ?? 0,
        polls: 0,
      }
    }
    return runtimeBySession[sessionId]
  }

  const advanceRuntime = (sessionId: string): RuntimeSession => {
    const rt = ensureRuntime(sessionId)
    rt.polls += 1
    if (
      options.completeAfterPolls != null &&
      rt.polls >= options.completeAfterPolls &&
      rt.overall_status === "RUNNING"
    ) {
      rt.overall_status = "PASS"
      rt.pages_needing_retry = 0
      for (const p of state.projects) {
        for (const a of p.audits) {
          if (a.audit_session_id === sessionId) {
            a.overall_status = "PASS"
            a.status = "COMPLETED"
            a.health_score = 80
          }
        }
      }
    }
    return rt
  }

  // Seed multi-platform group audits when restoring a group session.
  if (options.activeSession?.auditGroupId && options.activeSession.sessions) {
    const project =
      state.projects.find((p) => p.id === (options.activeSession?.projectId ?? 101)) ||
      state.projects[0]
    const groupId = options.activeSession.auditGroupId
    project.audits = Object.entries(options.activeSession.sessions).map(
      ([platform, slot], index) => ({
        id: slot.auditId ?? 2000 + index,
        audit_session_id: slot.sessionId,
        audit_group_id: groupId,
        overall_status: "RUNNING",
        status: "RUNNING",
        health_score: 0,
        created_date: new Date().toISOString(),
        technical_details: {
          audit_type: platform === "adobe_launch" ? "launch" : platform,
          scan_type: "tag_scan",
          audit_group_id: groupId,
        },
      })
    )
  }

  const dashboardProjects = () => {
    const list = [...state.projects]
    if (options.orphanDashboardRow) list.push(ORPHAN_DASHBOARD_PROJECT)
    return list
  }

  const auditPayloadFromRuntime = (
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

  const STATUS_FILTERS: Record<string, string> = {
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
      const audit = {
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
      }
      project.audits = [...(project.audits ?? []), audit]
    }
    return { sessionId, auditId, projectId }
  }

  const resolveRunAuditTypes = (body: Record<string, unknown>): string[] => {
    if (Array.isArray(body.audit_types)) return body.audit_types as string[]
    if (body.audit_type) return [asString(body.audit_type)]
    return ["launch"]
  }

  const auditsMatchingGroup = (groupId: string) => {
    const platforms: Array<Record<string, unknown>> = []
    for (const p of state.projects) {
      for (const a of p.audits) {
        const td = a.technical_details as
          | { audit_group_id?: string; audit_type?: string }
          | undefined
        const matches =
          asString(a.audit_group_id) === groupId ||
          asString(td?.audit_group_id) === groupId
        if (!matches) continue
        platforms.push({
          audit_type: td?.audit_type ?? "launch",
          audit_session_id: a.audit_session_id,
          audit_id: a.id,
          status: a.overall_status,
        })
      }
    }
    return platforms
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
      if (!(path.includes("/interaction-management/audit-scope") && method === "GET")) {
        return false
      }
      const mode = (url.searchParams.get("mode") || "default").toLowerCase()
      const requested = url.searchParams.getAll("tier_keys").filter(Boolean)
      const single = url.searchParams.get("tier_key")
      if (single && !requested.includes(single)) requested.unshift(single)
      if (mode === "tier") {
        const tierKeys = requested.length ? requested : ["tier_1"]
        const byTier: Record<string, string[]> = {}
        const union: string[] = []
        for (const key of tierKeys) {
          const keys = AUDIT_SCOPE_BY_TIER[key] || []
          byTier[key] = [...keys]
          for (const item of keys) {
            if (!union.includes(item)) union.push(item)
          }
        }
        await fulfill(route, {
          mode: "tier",
          tier_keys: tierKeys,
          by_tier: byTier,
          interaction_keys: union,
          total: union.length,
          tiers: AUDIT_SCOPE_TIERS,
        })
        return true
      }
      await fulfill(route, {
        mode: "default",
        interaction_keys: ["page_load", "click", "form_submit"],
        total: 3,
        tiers: AUDIT_SCOPE_TIERS,
      })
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
      await fulfill(route, {
        audit_group_id: groupId,
        project_id: options.activeSession?.projectId ?? 101,
        platforms: auditsMatchingGroup(groupId),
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
      if (!(path.includes("/run_audit") && method === "POST")) return false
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

  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return state
}

async function openAuditDashboard(page: Page) {
  await page.goto("/audit")
  await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
    timeout: 45_000,
  })
}

test.describe("Audit A — Dashboard", () => {
  test("lists projects with latest audit statuses", async ({ page }) => {
    await seedAuth(page)
    await installAuditMocks(page)
    await openAuditDashboard(page)

    await expect(page.getByText("Completed Site")).toBeVisible()
    await expect(page.getByText("Yet To Start Site")).toBeVisible()
    await expect(page.getByText("Running Site")).toBeVisible()
    await expect(page.getByText("Cancelled Site")).toBeVisible()

    await expect(page.getByText("Completed", { exact: true }).first()).toBeVisible()
    await expect(page.getByText("Yet to start", { exact: true }).first()).toBeVisible()
    await expect(page.getByText("In Progress", { exact: true }).first()).toBeVisible()
    await expect(page.getByText("Cancelled", { exact: true }).first()).toBeVisible()
  })

  test("status card and search narrow the list without starting an audit", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    const runBefore = state.runCalls
    await page.getByRole("button", { name: /Audit Completed/i }).click()
    await expect(page.getByText("Completed Site")).toBeVisible({ timeout: 15_000 })
    await expect(page.getByText("Yet To Start Site")).toHaveCount(0)
    expect(state.runCalls).toBe(runBefore)
    expect(state.lastDashboardQuery).toMatch(/status=completed/)

    await page.getByRole("button", { name: /Audit Completed/i }).click()
    await page.getByPlaceholder("Search projects...").fill("Fresh")
    await expect(page.getByText("Yet To Start Site")).toBeVisible({ timeout: 15_000 })
    await expect(page.getByText("Completed Site")).toHaveCount(0)
    expect(state.runCalls).toBe(runBefore)
  })

  test("Audit opens Configure audit wizard for the project", async ({ page }) => {
    await seedAuth(page)
    await installAuditMocks(page)
    await openAuditDashboard(page)

    const row = page.getByRole("row").filter({ hasText: "Yet To Start Site" })
    await row.getByRole("button", { name: /^Audit$/i }).click()

    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText("Which analytics stack should we inspect?")).toBeVisible()
  })

  test("View latest result opens Results for completed session", async ({ page }) => {
    await seedAuth(page)
    await installAuditMocks(page)
    await openAuditDashboard(page)

    const row = page.getByRole("row").filter({ hasText: "Completed Site" })
    await row.getByTitle("View Latest Audit Result").click()

    await expect(page).toHaveURL(/auditSessionId=sess-completed-101/, { timeout: 20_000 })
    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  })

  test("Cancel requires confirm, stops the run, and refreshes row", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    const row = page.getByRole("row").filter({ hasText: "Running Site" })
    await row.getByRole("button", { name: /^Cancel$/i }).click()

    await expect(page.getByRole("heading", { name: "Cancel Diagnosis" })).toBeVisible()
    await page.getByRole("button", { name: "Cancel Diagnosis" }).click()

    await expect(page.getByText("Diagnosis cancelled", { exact: true })).toBeVisible({
      timeout: 15_000,
    })
    expect(state.cancelCalls).toContain("sess-running-103")
    await expect(
      page.getByRole("row").filter({ hasText: "Running Site" }).getByText("Cancelled", { exact: true })
    ).toBeVisible({ timeout: 15_000 })
  })

  test("returning to /audit with active unfinished session restores Progress", async ({ page }) => {
    await seedAuthWithActiveSession(page, {
      auditSessionId: "sess-running-103",
      auditId: 1003,
      projectId: 103,
      overall_status: "RUNNING",
    })
    await installAuditMocks(page, {
      activeSession: {
        auditSessionId: "sess-running-103",
        auditId: 1003,
        projectId: 103,
        overall_status: "RUNNING",
      },
    })

    await page.goto("/audit")
    await expect(page).toHaveURL(/auditSessionId=sess-running-103/, { timeout: 20_000 })
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    await expect(page.getByRole("heading", { name: "Sites & findings" })).toHaveCount(0)
  })

  test("viewer can start audit actions and has no heal controls", async ({ page }) => {
    await seedAuth(page, "viewer")
    await installAuditMocks(page, { role: "viewer" })
    await openAuditDashboard(page)

    await expect(page.getByText("Completed Site")).toBeVisible()
    await expect(
      page.getByRole("row").filter({ hasText: "Completed Site" }).locator("button[title*='Start Audit']")
    ).toBeVisible()
    await expect(
      page.getByRole("row").filter({ hasText: "Completed Site" }).getByTitle("View Latest Audit Result")
    ).toBeVisible()
    await expect(page.getByRole("button", { name: /^Heal/i })).toHaveCount(0)
    await expect(page.getByRole("button", { name: /Roll ?back/i })).toHaveCount(0)
  })
})

test.describe("Audit B — Start-scan wizard", () => {
  test("Continue stays disabled when no tool is selected", async ({ page }) => {
    await seedAuth(page)
    await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
    const dialog = page.getByRole("dialog")
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    const adobeTool = dialog.getByRole("button", { name: /Adobe Analytics/i })

    // Detected tools may preselect; clearing selection must block Continue.
    if (await continueBtn.isEnabled()) {
      await adobeTool.click()
    }
    await expect(continueBtn).toBeDisabled()

    await adobeTool.click()
    await expect(continueBtn).toBeEnabled()
  })

  test("Tag Scan start persists tool, creates session, and enters Progress", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
    const dialog = page.getByRole("dialog")
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-tag_scan").click()
    await page.getByRole("button", { name: /^Start Tag Scan$/i }).click()

    await expect(page).toHaveURL(/auditSessionId=sess-new-/, { timeout: 30_000 })
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    expect(state.runCalls).toBe(1)
    expect(state.updateProjectCalls).toBeGreaterThanOrEqual(1)
    const body = state.lastRunBody as Record<string, unknown>
    const scanHint = JSON.stringify(body)
    expect(scanHint.toLowerCase()).toMatch(/tag/)
  })

  test("failed start leaves user able to retry without fake in-progress", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page, { runFail: true })
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
    const dialog = page.getByRole("dialog")
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()
    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-tag_scan").click()

    const alertPromise = page.waitForEvent("dialog")
    await page.getByRole("button", { name: /^Start Tag Scan$/i }).click()
    const alert = await alertPromise
    expect(alert.message()).toMatch(/Failed to start audit/i)
    await alert.accept()

    await expect(page).not.toHaveURL(/auditSessionId=sess-new-/)
    expect(state.runCalls).toBe(1)

    // No fake in-progress row; user can re-open wizard to retry.
    const yetRow = page.getByRole("row").filter({ hasText: "Yet To Start Site" })
    await expect(yetRow.getByText("Yet to start", { exact: true })).toBeVisible({ timeout: 15_000 })
    await yetRow.getByRole("button", { name: /^Audit$/i }).click()
    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
  })

  test("Project Selection is required when dashboard row is not in project list", async ({
    page,
  }) => {
    await seedAuth(page)
    await installAuditMocks(page, { orphanDashboardRow: true })
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Picker Only Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    await expect(page.getByRole("heading", { name: "Select Project" })).toBeVisible({
      timeout: 15_000,
    })
    await expect(page.getByText("Choose a project to run the analytics audit on")).toBeVisible()

    const confirm = page.getByRole("button", { name: /Continue to Audit Depth/i })
    await expect(confirm).toBeDisabled()

    await page.locator("#project-102").click()
    await expect(confirm).toBeEnabled()
    await confirm.click()

    await expect(page.getByText(/^Diagnosing /)).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/fresh\.example\.com/i).first()).toBeVisible()
  })

  test("Page Scan current page starts with page_scan scope only", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-page_scan").click()
    await page.locator("#page-scan-single").click()
    await dialog.getByRole("button", { name: /^Continue to interactions$/i }).click()

    await expect(page.getByText("Choose interactions to validate")).toBeVisible({
      timeout: 20_000,
    })
    await page.getByText("Select all interactions").click()
    await dialog.getByRole("button", { name: /^(Continue|Start audit|Run audit)$/i }).click()

    await expect(page).toHaveURL(/auditSessionId=sess-new-/, { timeout: 30_000 })
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    expect(state.runCalls).toBe(1)
    const body = state.lastRunBody as Record<string, unknown>
    expect(asString(body.scan_type)).toBe("page_scan")
    expect(body.urls == null || (Array.isArray(body.urls) && body.urls.length === 0)).toBe(true)
  })

  test("Page Scan by business priority sends tier snapshot", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    const yetRow = page.getByRole("row").filter({ hasText: "Yet To Start Site" })
    await yetRow
      .getByRole("button", { name: /Not Started \/ Cancelled|Start Audit|^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-page_scan").click()
    await page.locator("#page-scan-single").click()
    await dialog.getByRole("button", { name: /^Continue to interactions$/i }).click()

    await expect(page.getByText("What should Page Scan check on the site?")).toBeVisible({
      timeout: 20_000,
    })
    await dialog.getByText("By business priority").click()
    await expect(dialog.getByText(/Select tiers to include/i)).toBeVisible({ timeout: 15_000 })
    await expect(dialog.getByText("Select all interactions")).toBeVisible({ timeout: 15_000 })
    await dialog.getByText("Select all interactions").click()
    await dialog.getByRole("button", { name: /^(Continue|Start audit|Run audit)$/i }).click()

    await expect(page).toHaveURL(/auditSessionId=sess-new-/, { timeout: 30_000 })
    expect(state.runCalls).toBe(1)
    const body = state.lastRunBody as Record<string, unknown>
    expect(asString(body.interaction_scope_mode)).toBe("tier")
    expect(body.interaction_scope_tier_keys).toEqual(["tier_1"])
    expect(body.interaction_scope_by_tier).toEqual({
      tier_1: ["page_load", "click"],
    })
    expect(body.interaction_scope).toEqual(["page_load", "click"])
    expect(asString(body.scan_type)).toBe("page_scan")
  })

  test("Deep Scan starts with deep_scan and site-wide depth", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-deep_scan").click()
    await expect(
      page.getByText(/These actions are included in Deep Scan automatically/i)
    ).toBeVisible()
    await page.getByRole("button", { name: /^Start Deep Scan$/i }).click()

    await expect(page).toHaveURL(/auditSessionId=sess-new-/, { timeout: 30_000 })
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    const body = state.lastRunBody as Record<string, unknown>
    expect(asString(body.scan_type)).toBe("deep_scan")
    expect(asString(body.audit_depth)).toMatch(/all|entire|100/i)
  })

  test("empty manual URL list cannot start Page Scan", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-page_scan").click()
    await page.locator("#page-scan-manual").click()
    await expect(page.getByText("Manual URL list")).toBeVisible()

    await expect(dialog.getByRole("button", { name: /^Continue to interactions$/i })).toBeDisabled()
    expect(state.runCalls).toBe(0)
  })

  test("manual URL list Page Scan sends only those URLs", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-page_scan").click()
    await page.locator("#page-scan-manual").click()

    const urlInput = dialog.getByPlaceholder("https://example.com/page").first()
    await urlInput.fill("https://fresh.example.com/about")
    await dialog.getByRole("button", { name: /^Continue to interactions$/i }).click()

    await expect(page.getByText("Choose interactions to validate")).toBeVisible({
      timeout: 20_000,
    })
    await page.getByText("Select all interactions").click()
    await dialog.getByRole("button", { name: /^(Continue|Start audit|Run audit)$/i }).click()

    await expect(page).toHaveURL(/auditSessionId=sess-new-/, { timeout: 30_000 })
    expect(state.runCalls).toBe(1)
    const body = state.lastRunBody as Record<string, unknown>
    expect(asString(body.scan_type)).toBe("page_scan")
    expect(body.urls).toEqual(["https://fresh.example.com/about"])
  })

  test("multi-tool confirm creates group run and Progress URL", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page)
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Completed Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })

    // Ensure both detected tools are selected.
    const adobe = dialog.getByRole("button", { name: /Adobe Analytics/i })
    const gtm = dialog.getByRole("button", { name: /GTM & GA4/i })
    const selectedBadge = dialog.getByText(/\/\d+ selected/)
    await expect(selectedBadge).toBeVisible()
    // If only one is selected, toggle the missing one on.
    const badgeText = (await selectedBadge.textContent()) ?? ""
    if (!badgeText.startsWith("2/")) {
      // Click tools until both selected (toggle if needed).
      await adobe.click()
      await gtm.click()
      // Re-select if we toggled off.
      if (((await selectedBadge.textContent()) ?? "").startsWith("0/")) {
        await adobe.click()
        await gtm.click()
      } else if (((await selectedBadge.textContent()) ?? "").startsWith("1/")) {
        const stillNeedGtm = !(await gtm.getAttribute("class"))?.includes("border-[#249E5E]")
        if (stillNeedGtm) await gtm.click()
        else await adobe.click()
      }
    }
    await expect(dialog.getByText(/^2\//)).toBeVisible({ timeout: 5_000 })

    await dialog.getByRole("button", { name: /^Continue to scan depth$/i }).click()
    await expect(page.getByText("How deep should we inspect tracking?")).toBeVisible({ timeout: 15_000 })
    await page.locator("#scan-type-tag_scan").click()
    await page.getByRole("button", { name: /^Start Tag Scan$/i }).click()

    await expect(page).toHaveURL(/auditGroupId=group-e2e-/, { timeout: 30_000 })
    await expect(page).toHaveURL(/auditSessionId=sess-new-/)
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    expect(state.runCalls).toBe(1)
    const body = state.lastRunBody as Record<string, unknown>
    expect(Array.isArray(body.audit_types)).toBe(true)
    expect((body.audit_types as string[]).length).toBeGreaterThanOrEqual(2)
  })

  test("duplicate tool conflict shows dialog and does not start audit", async ({ page }) => {
    await seedAuth(page)
    const state = await installAuditMocks(page, { conflictOnUpdate: true })
    await openAuditDashboard(page)

    await page
      .getByRole("row")
      .filter({ hasText: "Yet To Start Site" })
      .getByRole("button", { name: /^Audit$/i })
      .click()

    const dialog = page.getByRole("dialog").filter({ hasText: "Configure audit" })
    await expect(dialog).toBeVisible({ timeout: 20_000 })
    const continueBtn = dialog.getByRole("button", { name: /^Continue to scan depth$/i })
    if (await continueBtn.isDisabled()) {
      await dialog.getByRole("button", { name: /Adobe Analytics/i }).click()
    }
    await continueBtn.click()

    await expect(page.getByRole("heading", { name: "Project already exists" })).toBeVisible({
      timeout: 15_000,
    })
    await expect(
      page.getByText(/domain and selected analytics tool already exists/i)
    ).toBeVisible()
    expect(state.runCalls).toBe(0)
    await expect(page).not.toHaveURL(/auditSessionId=sess-new-/)

    await page.getByRole("button", { name: /^OK$/i }).click()
    // Still on wizard / dashboard — not a fake in-progress run.
    await expect(page.getByLabel("Audit page progress")).toHaveCount(0)
  })
})

async function openProgressFromActiveSession(
  page: Page,
  options: AuditMockOptions = {}
) {
  const session: ActiveSessionSeed = options.activeSession ?? {
    auditSessionId: "sess-running-103",
    auditId: 1003,
    projectId: 103,
    overall_status: "RUNNING",
  }
  await seedAuthWithActiveSession(page, session)
  const state = await installAuditMocks(page, {
    ...options,
    activeSession: session,
  })
  await page.goto("/audit")
  await expect(page).toHaveURL(/auditSessionId=/, { timeout: 20_000 })
  await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
  return state
}

test.describe("Audit C — Progress", () => {
  test("Stop inspect requires confirm, cancels, and returns to Dashboard", async ({ page }) => {
    const state = await openProgressFromActiveSession(page)

    await page.getByRole("button", { name: /^Stop inspect$/i }).click()
    await expect(page.getByRole("heading", { name: "Stop this inspect?" })).toBeVisible()
    await page.getByRole("button", { name: /^Stop inspect$/i }).last().click()

    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 30_000,
    })
    expect(state.cancelCalls).toContain("sess-running-103")
    await expect(page).toHaveURL(/\/audit\/?$/, { timeout: 15_000 })
    await expect(
      page.getByRole("row").filter({ hasText: "Running Site" }).getByText("Cancelled", {
        exact: true,
      })
    ).toBeVisible({ timeout: 15_000 })
  })

  test("Retry failed pages appears when failures exist and requeues without wiping run", async ({
    page,
  }) => {
    const state = await openProgressFromActiveSession(page, { pagesNeedingRetry: 2 })

    await expect(page.getByRole("button", { name: /Retry failed pages \(2\)/i })).toBeVisible({
      timeout: 20_000,
    })
    await page.getByRole("button", { name: /Retry failed pages \(2\)/i }).click()

    await expect(page.getByText(/Requeued 2 failed page/i)).toBeVisible({ timeout: 15_000 })
    expect(state.retryCalls).toContain("sess-running-103")
    await expect(page.getByRole("button", { name: /Retry failed pages/i })).toHaveCount(0)
    // Progress view remains — run was not cancelled or completed.
    await expect(page.getByLabel("Audit page progress")).toBeVisible()
    expect(state.cancelCalls).toHaveLength(0)
  })

  test("See live findings opens Results while running; Back to Progress returns", async ({ page }) => {
    await openProgressFromActiveSession(page)

    await page.getByRole("button", { name: /^See live findings$/i }).click()

    await expect(page.getByRole("button", { name: /Back to Progress/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByText(/Live results — audit still running/i)).toBeVisible()
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)

    await page.getByRole("button", { name: /Back to Progress/i }).click()
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole("button", { name: /^See live findings$/i })).toBeVisible()
  })

  test("Back to Dashboard from progress returns in one click", async ({ page }) => {
    await openProgressFromActiveSession(page)

    await page.getByRole("button", { name: /Back to Dashboard/i }).click()

    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 15_000,
    })
    await expect(page.getByLabel("Audit page progress")).toHaveCount(0)
    await expect(page).toHaveURL(/\/audit\/?$/, { timeout: 15_000 })
  })

  test("on completion, user lands on Results for the finished audit", async ({ page }) => {
    await openProgressFromActiveSession(page, { completeAfterPolls: 2 })

    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByLabel("Audit page progress")).toHaveCount(0)
    await expect(page.getByText(/Live results — audit still running/i)).toHaveCount(0)
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
    await expect(page).toHaveURL(/skipLoading=true|auditSessionId=sess-running-103/)
  })

  test("multi-platform group completes only when all member sessions finish", async ({
    page,
  }) => {
    const groupSession: ActiveSessionSeed = {
      auditSessionId: "sess-mp-launch",
      auditId: 2001,
      projectId: 101,
      auditGroupId: "group-mp-e2e",
      auditType: "adobe_launch",
      auditDepth: "single",
      activePlatform: "adobe_launch",
      sessions: {
        adobe_launch: { sessionId: "sess-mp-launch", auditId: 2001 },
        gtm: { sessionId: "sess-mp-gtm", auditId: 2002 },
      },
    }

    await seedAuthWithActiveSession(page, groupSession)
    await installAuditMocks(page, {
      activeSession: groupSession,
      completeAfterPolls: 3,
    })

    await page.goto("/audit")
    await expect(page).toHaveURL(/auditGroupId=group-mp-e2e/, { timeout: 20_000 })
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })

    // Wait until group polling finishes both platforms → multi-platform Results.
    await expect(page.getByRole("tab", { name: /Adobe Launch/i })).toBeVisible({
      timeout: 60_000,
    })
    await expect(page.getByRole("tab", { name: /^GTM$/i })).toBeVisible()
    await expect(page.getByLabel("Audit page progress")).toHaveCount(0)

    await page.getByRole("tab", { name: /^GTM$/i }).click()
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 20_000,
    })
  })
})

/* -------------------------------------------------------------------------- */
/* Audit D — Results (single platform)                                        */
/* -------------------------------------------------------------------------- */

type ResultsMockMode = "completed" | "live" | "tag_draft" | "page_partial"

type ResultsMockOptions = {
  mode?: ResultsMockMode
  /** When false, platform-status reports disconnected (Connect before Heal). */
  deployConnected?: boolean
}

async function installAuditResultsMocks(page: Page, options: ResultsMockOptions = {}) {
  await mockVendorApis(page)
  const mode = options.mode ?? "completed"
  const deployConnected = options.deployConnected ?? true

  const state = {
    scenarioPolls: 0,
    draftSaveCalls: 0,
    lastDraftBody: null as unknown,
  }

  const projectId = 101
  let auditId = 1001
  if (mode === "tag_draft") auditId = 91
  else if (mode === "page_partial") auditId = 88
  else if (mode === "live") auditId = 1003

  let sessionId = "sess-results-1001"
  if (mode === "tag_draft") sessionId = "sess-tag-draft-91"
  else if (mode === "page_partial") sessionId = "sess-page-partial-88"
  else if (mode === "live") sessionId = "sess-running-103"

  const baseScenarios = [
    {
      id: 1,
      audit_id: auditId,
      scenario_id: "page_load",
      scenario_title: "Page Load Tracking",
      category: "Interaction Tracking Audit",
      status: "PASS",
      url: "https://results.example.com/",
      evidence: {},
      recommendation: "",
    },
    {
      id: 2,
      audit_id: auditId,
      scenario_id: "click_fail",
      scenario_title: "Click Tracking Missing",
      category: "Interaction Tracking Audit",
      status: "FAIL",
      url: "https://results.example.com/",
      evidence: {},
      recommendation: "Add click tracking",
    },
    {
      id: 3,
      audit_id: auditId,
      scenario_id: "form_warn",
      scenario_title: "Form Submit Mistracked",
      category: "Interaction Tracking Audit",
      status: "WARN",
      url: "https://results.example.com/about",
      evidence: {},
      recommendation: "",
      // Additive Phase 6/7 field — UI must keep rendering WARN rows.
      blocked_reason: "consent",
    },
  ]

  const coverageSummaryForMode = () => {
    if (mode === "tag_draft") {
      return {
        scan_type: "tag_scan",
        completeness_status: "partial",
        draft_metric_count: 2,
      }
    }
    if (mode === "page_partial") {
      return {
        scan_type: "page_scan",
        completeness_status: "partial",
        urls_declared: 2,
        urls_checked: 1,
        urls_failed: 1,
      }
    }
    return undefined
  }

  const buildAudit = () => {
    const finished = mode !== "live"
    const polls = state.scenarioPolls
    let completedUrls = 2
    if (mode === "live") {
      completedUrls = polls >= 2 ? 2 : 1
    }
    let overall = "PASS"
    if (mode === "live") overall = "RUNNING"
    else if (mode === "tag_draft" || mode === "page_partial") overall = "COMPLETED"

    const technical: Record<string, unknown> = {
      audit_type: mode === "tag_draft" ? "launch" : "gtm",
      scan_type: mode === "tag_draft" ? "tag_scan" : "page_scan",
    }

    if (mode === "tag_draft") {
      technical.tag_scan = {
        mapping: { platform: "launch", items: [] },
        draft_blueprint: {
          project_title: "Completed Site",
          goals: [{ goal_id: -1, goal_name: "Draft from Tag Scan", metrics: [{ name: "pageView" }] }],
          draft_meta: { metric_count: 2 },
        },
      }
    }

    if (mode === "page_partial") {
      technical.requested_urls = [
        "https://results.example.com/",
        "https://results.example.com/about",
      ]
      technical.successful_urls = ["https://results.example.com/"]
      technical.failed_urls = ["https://results.example.com/about"]
    }

    return {
      id: auditId,
      audit_session_id: sessionId,
      project_id: projectId,
      url: "https://results.example.com/",
      overall_status: overall,
      status: finished ? "COMPLETED" : "RUNNING",
      health_score: 72,
      total_scenarios: baseScenarios.length,
      passed_scenarios: 1,
      failed_scenarios: 1,
      warning_scenarios: 1,
      created_date: "2026-08-05T10:00:00+00:00",
      recommendations: [],
      evidence_summary: {
        scan_type: technical.scan_type,
        completeness_status: mode === "page_partial" || mode === "tag_draft" ? "partial" : "complete",
        validation_status: mode === "tag_draft" ? "issues_found" : "not_run",
        validation_issue_count: mode === "tag_draft" ? 1 : 0,
        completed_urls: completedUrls,
        total_urls: 2,
        total_pages_scanned: completedUrls,
        scanning_time: "2s",
        total_issues_found: 2,
        category_scores: { "Interaction Tracking Audit": 72 },
        tag_scan_disclaimer:
          mode === "tag_draft"
            ? "Configuration assessment only — does not prove tags fired on live pages."
            : undefined,
        page_scan_disclaimer:
          mode === "page_partial"
            ? "Runtime browser assessment of the pages you selected only."
            : undefined,
        coverage_summary: coverageSummaryForMode(),
      },
      technical_details: technical,
    }
  }

  const scenariosForPoll = () => {
    state.scenarioPolls += 1
    if (mode === "live" && state.scenarioPolls < 2) {
      return [baseScenarios[0]]
    }
    if (mode === "page_partial") {
      return [baseScenarios[0]]
    }
    if (mode === "tag_draft") {
      return [
        {
          ...baseScenarios[0],
          category: "Tag Scan",
          scenario_id: "tag_mapped",
          scenario_title: "Mapped XDR item",
        },
        {
          ...baseScenarios[1],
          category: "Tag Scan",
          scenario_id: "tag_missing",
          scenario_title: "Missing XDR item",
          status: "FAIL",
        },
      ]
    }
    return baseScenarios
  }

  const resultsHandlers: MockRouteHandler[] = [
    async ({ route, path }) => {
      if (!(path.includes(".") && !path.includes("/api/"))) return false
      await route.continue()
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/audit/interaction-filters") && method === "GET")) return false
      await fulfill(route, INTERACTION_FILTERS_PAYLOAD)
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/configuration/integrations/platform-status") && method === "GET")) {
        return false
      }
      await fulfill(route, {
        platforms: {
          gtm: {
            integration: "gtm",
            connected: deployConnected,
            status: deployConnected ? "connected" : "disconnected",
          },
          adobe_launch: {
            integration: "adobe_launch",
            connected: deployConnected,
            status: deployConnected ? "connected" : "disconnected",
          },
          adobe_experience_platform: {
            integration: "adobe_experience_platform",
            connected: false,
            status: "disconnected",
          },
        },
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/autotag/by-project/") && method === "GET")) return false
      if (!deployConnected) {
        await fulfill(route, { detail: "not found" }, 404)
        return true
      }
      await fulfill(route, {
        project_id: projectId,
        configurations: [
          {
            id: 9,
            implementation_id: "gtm_impl_e2e",
            auto_tag_schema_details: { gtm_account_id: "1", gtm_container_id: "GTM-E2E" },
          },
        ],
      })
      return true
    },
    async ({ route, path, method, request }) => {
      if (!(path.includes("/complete-details/from-tag-scan-draft") && method === "POST")) {
        return false
      }
      state.draftSaveCalls += 1
      state.lastDraftBody = request.postDataJSON()
      await fulfill(route, {
        message: "Tag Scan draft blueprint saved as project complete details",
        project_id: projectId,
        goals_count: 1,
        metrics_count: 2,
        xdr_status_updated: true,
        source: "tag_scan_draft",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/dashboard") && method === "GET")) {
        return false
      }
      await fulfill(route, {
        count: 1,
        total_records: 1,
        total_pages: 1,
        page: 1,
        page_size: 10,
        projects: [
          {
            id: projectId,
            title: "Completed Site",
            project_name: "Completed Site",
            project_domain_url: "https://results.example.com/",
            project_analytics_tool: "Google Tag Manager",
            project_detected_tools: "Google Tag Manager",
            created_date: "2026-07-01T10:00:00+00:00",
            audits: [buildAudit()],
          },
        ],
        summary: {
          completed: 1,
          completed_this_month: 1,
          yet_to_start: 0,
          cancelled: 0,
          cancelled_this_quarter: 0,
          action_needed: 0,
        },
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!((path === "/api/projects" || path.endsWith("/projects")) && method === "GET")) {
        return false
      }
      await fulfill(route, {
        projects: [
          {
            id: projectId,
            title: "Completed Site",
            project_name: "Completed Site",
            project_domain_url: "https://results.example.com/",
            project_analytics_tool: "Google Tag Manager",
            project_detected_tools: "Google Tag Manager",
            created_date: "2026-07-01T10:00:00+00:00",
            audits: [],
          },
        ],
        count: 1,
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "GET")) return false
      await fulfill(route, {
        id: projectId,
        title: "Completed Site",
        project_domain_url: "https://results.example.com/",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) return false
      await fulfill(route, buildAudit())
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
      await fulfill(route, scenariosForPoll())
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/(status|logs)$/.test(path) && method === "GET")) {
        return false
      }
      if (path.endsWith("/logs")) {
        await fulfill(route, { logs: [{ message: "live", timestamp: new Date().toISOString() }] })
        return true
      }
      await fulfill(route, {
        status: mode === "live" ? "RUNNING" : "COMPLETED",
        progress_percentage: mode === "live" ? 50 : 100,
        current_activity: mode === "live" ? "Auditing" : "Completed",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/?]+$/.test(path) && method === "GET")) return false
      await fulfill(route, buildAudit())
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
  ]

  const apiHandler = async (route: Route) => {
    if (await dispatchMockRoutes(route, resultsHandlers)) return
    await fulfill(route, { ok: true })
  }

  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return { state, projectId, auditId, sessionId }
}

async function openCompletedResults(
  page: Page,
  options: ResultsMockOptions = {}
) {
  await seedAuth(page)
  const ctx = await installAuditResultsMocks(page, { mode: "completed", ...options })
  await page.goto(
    `/audit?projectId=${ctx.projectId}&auditId=${ctx.auditId}&auditSessionId=${ctx.sessionId}&skipLoading=true`
  )
  await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
    timeout: 45_000,
  })
  await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  return ctx
}

test.describe("Audit D — Results", () => {
  test("live Results refreshes new scenarios without full page reload", async ({ page }) => {
    await seedAuthWithActiveSession(page, {
      auditSessionId: "sess-running-103",
      auditId: 1003,
      projectId: 101,
      overall_status: "RUNNING",
      auditType: "gtm",
    })
    await installAuditResultsMocks(page, { mode: "live" })

    await page.goto("/audit")
    await expect(page.getByLabel("Audit page progress")).toBeVisible({ timeout: 30_000 })
    await page.getByRole("button", { name: /^See live findings$/i }).click()

    await expect(page.getByText(/Live results — audit still running/i)).toBeVisible({
      timeout: 30_000,
    })

    // First poll(s) expose a single scenario; later polls add FAIL/WARN rows.
    await expect(page.getByText(/\d+ scenario\(s\)/i).first()).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole("row").filter({ hasText: "Dark Data" })).toBeVisible({
      timeout: 25_000,
    })
    await expect(page.getByRole("row").filter({ hasText: "Mistracked" })).toBeVisible()
    await expect(page.getByText(/\d+ of \d+ pages completed/i)).toBeVisible()
    await expect(page).not.toHaveURL(/skipLoading=true/)
  })

  test("filter panel AND filters and Clear resets the visible set", async ({ page }) => {
    await openCompletedResults(page)

    await expect(page.getByText("Filter Results")).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole("row").filter({ hasText: "Accurate" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Dark Data" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Mistracked" })).toBeVisible()

    await page.getByRole("combobox").filter({ hasText: "All issue types" }).click()
    await page.getByRole("option", { name: /^Dark Data$/i }).click()

    await expect(page.getByRole("row").filter({ hasText: "Dark Data" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Accurate" })).toHaveCount(0)
    await expect(page.getByRole("row").filter({ hasText: "Mistracked" })).toHaveCount(0)

    await page.getByRole("button", { name: /Clear filters/i }).click()
    await expect(page.getByRole("row").filter({ hasText: "Accurate" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Dark Data" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Mistracked" })).toBeVisible()
  })

  test("Select All applies to filtered healable rows only", async ({ page }) => {
    await openCompletedResults(page, { deployConnected: true })

    await page.getByRole("combobox").filter({ hasText: "All issue types" }).click()
    await page.getByRole("option", { name: /^Dark Data$/i }).click()
    await expect(page.getByRole("row").filter({ hasText: "Dark Data" })).toBeVisible()
    await expect(page.getByRole("row").filter({ hasText: "Accurate" })).toHaveCount(0)

    const selectAll = page.getByRole("button", { name: /^Select All$/i })
    await expect(selectAll).toBeVisible({ timeout: 15_000 })
    await selectAll.click()
    await expect(page.getByRole("button", { name: /^Deselect All$/i })).toBeVisible()

    // Filtered Dark Data row can heal once selected.
    const darkRow = page.getByRole("row").filter({ hasText: "Dark Data" })
    await expect(darkRow.getByRole("button", { name: /^Heal Now$/i })).toBeEnabled()
  })

  test("Save draft blueprint persists Tag Scan draft and confirms success", async ({ page }) => {
    await seedAuth(page)
    const ctx = await installAuditResultsMocks(page, { mode: "tag_draft" })
    await page.goto(
      `/audit?projectId=${ctx.projectId}&auditId=${ctx.auditId}&auditSessionId=${ctx.sessionId}&skipLoading=true`
    )

    await expect(page.getByRole("button", { name: /Save draft blueprint/i })).toBeVisible({
      timeout: 45_000,
    })
    await page.getByRole("button", { name: /Save draft blueprint/i }).click()

    await expect(page.getByText(/Draft blueprint saved/i)).toBeVisible({ timeout: 15_000 })
    expect(ctx.state.draftSaveCalls).toBe(1)
    const body = ctx.state.lastDraftBody as Record<string, unknown>
    expect(body.audit_id).toBe(ctx.auditId)
    expect(body.draft_blueprint).toBeTruthy()
  })

  test("partial download exports currently loaded results only", async ({ page }) => {
    await seedAuth(page)
    const ctx = await installAuditResultsMocks(page, { mode: "page_partial" })
    await page.goto(
      `/audit?projectId=${ctx.projectId}&auditId=${ctx.auditId}&auditSessionId=${ctx.sessionId}&skipLoading=true`
    )

    await expect(page.getByRole("button", { name: /Download partial results/i })).toBeVisible({
      timeout: 45_000,
    })
    const downloadPromise = page.waitForEvent("download", { timeout: 20_000 })
    await page.getByRole("button", { name: /Download partial results/i }).click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toMatch(/partial\.csv$/i)
  })

  test("Connect is offered before Heal when platform credentials are missing", async ({
    page,
  }) => {
    await openCompletedResults(page, { deployConnected: false })

    await expect(
      page.getByText(/Connect .+ under Configuration → App Integrations to enable Auto Heal/i)
    ).toBeVisible({ timeout: 30_000 })
    await expect(
      page.getByRole("button", { name: /Connect .+ in App Integrations/i })
    ).toBeVisible()

    // Bulk Select All carries the connect gate title when credentials are missing.
    await expect(page.getByRole("button", { name: /^Select All$/i })).toHaveAttribute(
      "title",
      /Connect .+ to enable Auto Heal/i
    )
  })

  test("Back to Dashboard clears live mode and shows refreshed dashboard", async ({ page }) => {
    await openCompletedResults(page)

    await page.getByRole("button", { name: /Back to Dashboard/i }).click()
    await expect(page).toHaveURL(/\/audit\/?$/, { timeout: 15_000 })
    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.getByText(/Live results — audit still running/i)).toHaveCount(0)
  })
})

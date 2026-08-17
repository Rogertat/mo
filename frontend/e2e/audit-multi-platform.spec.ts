import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import {
  dispatchMockRoutes,
  type MockRouteHandler,
} from "./fixtures/mock-route-dispatch"
import { DEFAULT_HEAL_INTERACTION_MAPPINGS_API } from "../lib/heal-interaction-defaults"

/**
 * Domain 04 — Audit E Multi-platform results.
 * Mocks backend HTTP; no live CDP / vendor calls.
 */

const PROJECT_ID = 101
const GROUP_ID = "group-e-mp"
const LAUNCH_SESSION = "sess-e-launch"
const GTM_SESSION = "sess-e-gtm"
const LAUNCH_AUDIT_ID = 2101
const GTM_AUDIT_ID = 2102
const SITE_URL = "https://multi.example.com/"

type MpMode = "completed" | "running"

type MpMockState = {
  cancelCalls: string[]
  scenarioFetches: string[]
  lastGtmTriggerBody: Record<string, unknown> | null
  gtmTriggerPosts: number
}

async function fulfill(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

async function seedAuth(
  page: Page,
  options: {
    seedSessions?: boolean
    mode?: MpMode
  } = {}
) {
  const token = buildTestJwt({ role: "admin", email: TEST_USER.email, sub: "1" })
  const user = { ...TEST_USER, role: "admin" }
  const mode = options.mode ?? "completed"
  await page.addInitScript(
    ({ authToken, userData, seedSessions, groupId, mode: runMode }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
      if (seedSessions) {
        sessionStorage.setItem(
          "xelera:active_analytics_presence_audit",
          JSON.stringify({
            auditSessionId: "sess-e-launch",
            auditId: 2101,
            projectId: 101,
            auditDepth: "single",
            auditType: "adobe_launch",
            auditGroupId: groupId,
            activePlatform: "adobe_launch",
            overall_status: runMode === "running" ? "RUNNING" : "PASS",
            sessions: {
              adobe_launch: { sessionId: "sess-e-launch", auditId: 2101 },
              gtm: { sessionId: "sess-e-gtm", auditId: 2102 },
            },
          })
        )
      }
    },
    {
      authToken: token,
      userData: user,
      seedSessions: options.seedSessions ?? true,
      groupId: GROUP_ID,
      mode,
    }
  )
}

function buildAudit(sessionId: string, auditId: number, auditType: "launch" | "gtm", status: string) {
  const finished = status === "PASS" || status === "COMPLETED" || status === "CANCELLED"
  return {
    id: auditId,
    audit_session_id: sessionId,
    audit_group_id: GROUP_ID,
    project_id: PROJECT_ID,
    url: SITE_URL,
    overall_status: status,
    status: finished ? (status === "CANCELLED" ? "CANCELLED" : "COMPLETED") : "RUNNING",
    health_score: finished && status !== "CANCELLED" ? 75 : 0,
    total_scenarios: 2,
    passed_scenarios: 1,
    failed_scenarios: 1,
    warning_scenarios: 0,
    created_date: "2026-08-05T10:00:00+00:00",
    recommendations: [],
    evidence_summary: {
      scan_type: "page_scan",
      completeness_status: "complete",
      completed_urls: finished ? 1 : 0,
      total_urls: 1,
      total_pages_scanned: finished ? 1 : 0,
      scanning_time: "1s",
      total_issues_found: 1,
      category_scores: { "Interaction Tracking Audit": 75 },
    },
    technical_details: {
      audit_type: auditType,
      scan_type: "page_scan",
      audit_group_id: GROUP_ID,
    },
  }
}

function scenariosFor(sessionOrAuditKey: string) {
  const key = String(sessionOrAuditKey ?? "")
  const isLaunch =
    key === LAUNCH_SESSION ||
    key === String(LAUNCH_AUDIT_ID) ||
    key.includes("launch")
  if (isLaunch) {
    return [
      {
        id: 1,
        audit_id: LAUNCH_AUDIT_ID,
        scenario_id: "adobe_launch",
        scenario_title: "Launch Platform Marker",
        category: "Tag Presence Audit",
        status: "PASS",
        url: SITE_URL,
        evidence: {},
        recommendation: "",
      },
      {
        id: 2,
        audit_id: LAUNCH_AUDIT_ID,
        scenario_id: "button_click_tracking",
        scenario_title: "Launch Click Gap",
        category: "Interaction Tracking Audit",
        status: "FAIL",
        url: SITE_URL,
        evidence: {},
        recommendation: "Fix Launch click",
        interaction_filter_key: "click",
      },
    ]
  }
  return [
    {
      id: 3,
      audit_id: GTM_AUDIT_ID,
      scenario_id: "gtm_tag_presence",
      scenario_title: "GTM Platform Marker",
      category: "Tag Presence Audit",
      status: "PASS",
      url: SITE_URL,
      evidence: {},
      recommendation: "",
    },
    {
      id: 4,
      audit_id: GTM_AUDIT_ID,
      scenario_id: "button_click_tracking",
      scenario_title: "GTM Click Gap",
      category: "Interaction Tracking Audit",
      status: "FAIL",
      url: SITE_URL,
      evidence: {},
      recommendation: "Fix GTM click",
      interaction_filter_key: "click",
    },
  ]
}

/** Active platform panel (inactive tabs stay mounted with `hidden`). */
function activePanel(page: Page) {
  return page.locator("div.flex-1 > div.block")
}

async function installMultiPlatformMocks(page: Page, mode: MpMode = "completed") {
  await mockVendorApis(page)

  const statusBySession: Record<string, string> = {
    [LAUNCH_SESSION]: mode === "running" ? "RUNNING" : "PASS",
    [GTM_SESSION]: mode === "running" ? "RUNNING" : "PASS",
  }

  const state: MpMockState = {
    cancelCalls: [],
    scenarioFetches: [],
    lastGtmTriggerBody: null,
    gtmTriggerPosts: 0,
  }

  const apiHandler = async (route: Route) => {
  const handlers: MockRouteHandler[] = [
    async ({ route, path, method, url, request }) => {
      if (!(path.includes(".") && !path.includes("/api/"))) {
        return false
      }
            await route.continue()
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/public/features") && method === "GET")) {
        return false
      }
            await fulfill(route, { approval_enabled: false })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/heal/interaction-mappings"))) {
        return false
      }
            await fulfill(route, DEFAULT_HEAL_INTERACTION_MAPPINGS_API)
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/configuration/integrations/platform-status") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              platforms: {
                gtm: { integration: "gtm", connected: true, status: "connected" },
                adobe_launch: {
                  integration: "adobe_launch",
                  connected: true,
                  status: "connected",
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
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/complete-details") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              project_id: PROJECT_ID,
              details: {
                goals: [
                  {
                    goal_name: "MP Click Goal",
                    kpi_categories: [
                      {
                        kpi_category_name: "Engagement",
                        kpis: [
                          {
                            kpi_name: "CTA",
                            metrics: [
                              {
                                metric_id: 301,
                                metric_name: "CTA Click",
                                events: [
                                  {
                                    datalayer_event_name: "clickInteraction",
                                    event_trigger_type: "click",
                                    datalayer_paths: ["internalcampaign.name"],
                                  },
                                ],
                              },
                            ],
                          },
                        ],
                      },
                    ],
                  },
                ],
              },
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/complete-details") && method === "POST")) {
        return false
      }
            await fulfill(route, { message: "saved", project_id: PROJECT_ID })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/autotag/by-project/") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              project_id: PROJECT_ID,
              configurations: [
                {
                  id: 9,
                  implementation_id: "gtm_impl_mp",
                  auto_tag_schema_details: {
                    gtm_account_id: "1",
                    gtm_container_id: "GTM-MP",
                  },
                },
                {
                  id: 10,
                  implementation_id: null,
                  auto_tag_schema_details: {
                    property_mode: "existing",
                    property_id: "PR1234567890123456789012",
                    selected_existing_property: "PR1234567890123456789012",
                  },
                },
              ],
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/gtm/trigger-implementation") && method === "POST")) {
        return false
      }
            state.gtmTriggerPosts += 1
            state.lastGtmTriggerBody = request.postDataJSON() as Record<string, unknown>
            await fulfill(route, {
              implementation_id: "gtm_impl_mp_run",
              config_id: 9,
              status: "started",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/analytics-presence-audit/by-group/") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              audit_group_id: GROUP_ID,
              project_id: PROJECT_ID,
              platforms: [
                {
                  audit_type: "launch",
                  audit_session_id: LAUNCH_SESSION,
                  audit_id: LAUNCH_AUDIT_ID,
                  status: statusBySession[LAUNCH_SESSION],
                },
                {
                  audit_type: "gtm",
                  audit_session_id: GTM_SESSION,
                  audit_id: GTM_AUDIT_ID,
                  status: statusBySession[GTM_SESSION],
                },
              ],
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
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
                  id: PROJECT_ID,
                  title: "Multi Platform Site",
                  project_name: "Multi Platform Site",
                  project_domain_url: SITE_URL,
                  project_analytics_tool: "Adobe Analytics",
                  project_detected_tools: "Adobe Analytics, Google Tag Manager",
                  created_date: "2026-07-01T10:00:00+00:00",
                  audits: [
                    buildAudit(
                      LAUNCH_SESSION,
                      LAUNCH_AUDIT_ID,
                      "launch",
                      statusBySession[LAUNCH_SESSION]
                    ),
                    buildAudit(GTM_SESSION, GTM_AUDIT_ID, "gtm", statusBySession[GTM_SESSION]),
                  ],
                },
              ],
              summary: {
                completed: mode === "completed" ? 1 : 0,
                completed_this_month: mode === "completed" ? 1 : 0,
                yet_to_start: 0,
                cancelled: 0,
                cancelled_this_quarter: 0,
                action_needed: 0,
              },
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!((path === "/api/projects" || path.endsWith("/projects")) && method === "GET")) {
        return false
      }
            await fulfill(route, {
              projects: [
                {
                  id: PROJECT_ID,
                  title: "Multi Platform Site",
                  project_name: "Multi Platform Site",
                  project_domain_url: SITE_URL,
                  project_analytics_tool: "Adobe Analytics",
                  project_detected_tools: "Adobe Analytics, Google Tag Manager",
                  created_date: "2026-07-01T10:00:00+00:00",
                  audits: [],
                },
              ],
              count: 1,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "GET")) {
        return false
      }
            await fulfill(route, {
              id: PROJECT_ID,
              title: "Multi Platform Site",
              project_domain_url: SITE_URL,
              project_industry_id: 1,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/cancel$/.test(path) && method === "POST")) {
        return false
      }
            const sessionId = path.split("/").slice(-2)[0]
            state.cancelCalls.push(sessionId)
            statusBySession[sessionId] = "CANCELLED"
            await fulfill(route, {
              audit_session_id: sessionId,
              status: "CANCELLED",
              message: "cancelled",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) {
        return false
      }
            const id = Number(path.split("/").pop())
            if (id === GTM_AUDIT_ID) {
              await fulfill(
                route,
                buildAudit(GTM_SESSION, GTM_AUDIT_ID, "gtm", statusBySession[GTM_SESSION])
              )
            return true
            }
            await fulfill(
              route,
              buildAudit(LAUNCH_SESSION, LAUNCH_AUDIT_ID, "launch", statusBySession[LAUNCH_SESSION])
            )
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
            const sessionId = path.split("/").slice(-2)[0]
            state.scenarioFetches.push(sessionId)
            await fulfill(route, scenariosFor(sessionId))
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/(status|logs)$/.test(path) && method === "GET")) {
        return false
      }
            const sessionId = path.split("/").slice(-2)[0]
            const status = statusBySession[sessionId] ?? "RUNNING"
            if (path.endsWith("/logs")) {
              await fulfill(route, {
                logs: [{ message: status, timestamp: new Date().toISOString() }],
              })
            return true
            }
            const finished = status === "PASS" || status === "COMPLETED" || status === "CANCELLED"
            await fulfill(route, {
              audit_session_id: sessionId,
              status: finished
                ? status === "CANCELLED"
                  ? "CANCELLED"
                  : "COMPLETED"
                : "RUNNING",
              progress_percentage: finished ? 100 : 40,
              current_activity: finished ? "Completed" : "Auditing",
              overall_status: status,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/?]+$/.test(path) && method === "GET")) {
        return false
      }
            const sessionId = path.split("/").pop() ?? ""
            if (sessionId === GTM_SESSION || sessionId.includes("gtm")) {
              await fulfill(
                route,
                buildAudit(GTM_SESSION, GTM_AUDIT_ID, "gtm", statusBySession[GTM_SESSION])
              )
            return true
            }
            await fulfill(
              route,
              buildAudit(LAUNCH_SESSION, LAUNCH_AUDIT_ID, "launch", statusBySession[LAUNCH_SESSION])
            )
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/audit/interaction-filters") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              filter_keys: [
                {
                  key: "page_load",
                  label: "Page Load",
                  taxonomy_category_key: "navigation",
                  taxonomy_category_label: "Navigation",
                  is_active: true,
                  sort_order: 1,
                },
                {
                  key: "click",
                  label: "Click",
                  taxonomy_category_key: "engagement",
                  taxonomy_category_label: "Engagement",
                  is_active: true,
                  sort_order: 1,
                },
              ],
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/kpi/") || path.includes("/goals"))) {
        return false
      }
            await fulfill(route, [])
            return true
    
    }
  ]
  if (await dispatchMockRoutes(route, handlers)) return
  await fulfill(route, { ok: true })
}

  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return state
}

async function openCompletedGroupResults(page: Page) {
  await seedAuth(page, { seedSessions: true, mode: "completed" })
  const state = await installMultiPlatformMocks(page, "completed")
  await page.goto(
    `/audit?fromNewTab=true&projectId=${PROJECT_ID}&auditGroupId=${GROUP_ID}&auditSessionId=${LAUNCH_SESSION}&auditId=${LAUNCH_AUDIT_ID}&activePlatform=adobe_launch&skipLoading=true`
  )
  await expect(page.getByRole("tab", { name: /Adobe Launch/i })).toBeVisible({
    timeout: 45_000,
  })
  await expect(page.getByRole("tab", { name: /^GTM$/i })).toBeVisible()
  return state
}

test.describe("Audit E — Multi-platform results", () => {
  test("group URL shows one tab per platform session", async ({ page }) => {
    await openCompletedGroupResults(page)

    await expect(page.getByRole("tab", { name: /Adobe Launch/i })).toBeVisible()
    await expect(page.getByRole("tab", { name: /^GTM$/i })).toBeVisible()
    await expect(page).toHaveURL(/auditGroupId=group-e-mp/)
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 30_000,
    })
  })

  test("switching tabs shows platform scenarios without losing group context", async ({
    page,
  }) => {
    await openCompletedGroupResults(page)

    const panel = () => activePanel(page)
    await expect(panel().getByText("Launch Click Gap").first()).toBeVisible({ timeout: 30_000 })
    await expect(panel().getByText("GTM Click Gap")).toHaveCount(0)

    await page.getByRole("tab", { name: /^GTM$/i }).click()
    await expect(panel().getByText("GTM Click Gap").first()).toBeVisible({ timeout: 30_000 })
    await expect(panel().getByText("Launch Click Gap")).toHaveCount(0)

    await page.getByRole("tab", { name: /Adobe Launch/i }).click()
    await expect(panel().getByText("Launch Click Gap").first()).toBeVisible({ timeout: 20_000 })
    await expect(page).toHaveURL(/auditGroupId=group-e-mp/)
  })

  test("Cancel all stops every running platform and returns to Dashboard", async ({ page }) => {
    await seedAuth(page, { seedSessions: true, mode: "running" })
    const state = await installMultiPlatformMocks(page, "running")

    await page.goto(
      `/audit?fromNewTab=true&projectId=${PROJECT_ID}&auditGroupId=${GROUP_ID}&auditSessionId=${LAUNCH_SESSION}&auditId=${LAUNCH_AUDIT_ID}&activePlatform=adobe_launch&skipLoading=true`
    )

    await expect(page.getByRole("tab", { name: /Adobe Launch/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByRole("button", { name: /^Cancel all$/i })).toBeVisible({
      timeout: 30_000,
    })

    await page.getByRole("button", { name: /^Cancel all$/i }).click()

    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page).toHaveURL(/\/audit\/?$/)
    expect(state.cancelCalls.sort((a, b) => a.localeCompare(b))).toEqual(
      [GTM_SESSION, LAUNCH_SESSION].sort((a, b) => a.localeCompare(b))
    )
  })

  test("heal on GTM tab does not mutate Launch session scenarios", async ({ page }) => {
    const state = await openCompletedGroupResults(page)
    const panel = () => activePanel(page)

    await expect(panel().getByText("Launch Click Gap").first()).toBeVisible({ timeout: 30_000 })
    const launchFetchesBefore = state.scenarioFetches.filter(
      (s) => s === LAUNCH_SESSION || s === String(LAUNCH_AUDIT_ID)
    ).length

    await page.getByRole("tab", { name: /^GTM$/i }).click()
    await expect(panel().getByText("GTM Click Gap").first()).toBeVisible({ timeout: 30_000 })

    await panel().getByRole("combobox").filter({ hasText: "All issue types" }).click()
    await page.getByRole("option", { name: /^Dark Data$/i }).click()
    const darkRow = panel().getByRole("row").filter({ hasText: "Dark Data" })
    await expect(darkRow).toBeVisible()
    await darkRow.locator('input[type="checkbox"]').check({ force: true })

    const healNow = darkRow.getByRole("button", { name: /^Heal Now$/i })
    await expect(healNow).toBeEnabled()
    await healNow.click()

    const blockers = page.getByRole("heading", { name: /Auto Heal prerequisites/i })
    if (await blockers.isVisible().catch(() => false)) {
      const proceed = page.getByRole("button", { name: /Proceed with GTM deploy/i })
      if (await proceed.isEnabled()) {
        await proceed.click()
      } else {
        await page.getByRole("button", { name: /^Close$/i }).click()
        await panel().getByRole("button", { name: /Auto Heal All/i }).click({ force: true })
      }
    }

    const dialog = page.getByRole("alertdialog")
    await expect(
      dialog.getByRole("heading", { name: /Auto Heal selected issues/i })
    ).toBeVisible({ timeout: 20_000 })
    await dialog.getByRole("button", { name: /^Proceed$/i }).click()

    await expect.poll(() => state.gtmTriggerPosts, { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
    expect(state.lastGtmTriggerBody?.project_id).toBe(PROJECT_ID)

    await page.getByRole("tab", { name: /Adobe Launch/i }).click()
    await expect(panel().getByText("Launch Click Gap").first()).toBeVisible({ timeout: 20_000 })
    await expect(panel().getByText("GTM Click Gap")).toHaveCount(0)
    await expect(panel().getByText("GTM Platform Marker")).toHaveCount(0)

    expect(
      state.scenarioFetches.filter((s) => s === LAUNCH_SESSION || s === String(LAUNCH_AUDIT_ID))
        .length
    ).toBeGreaterThanOrEqual(launchFetchesBefore)
    expect(
      state.scenarioFetches.some((s) => s === GTM_SESSION || s === String(GTM_AUDIT_ID))
    ).toBe(true)
  })
})

import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import {
  dispatchMockRoutes,
  type MockRouteHandler,
} from "./fixtures/mock-route-dispatch"
import { DEFAULT_HEAL_INTERACTION_MAPPINGS_API } from "../lib/heal-interaction-defaults"
import { asString } from "@/lib/as-string"

/**
 * Domain 04 — Audit D2 Heal / Rollback (Results).
 * Mocks backend HTTP; no live CDP / vendor calls.
 */

const PROJECT_ID = 101
const AUDIT_ID = 1001
const SESSION_ID = "sess-heal-1001"
const RESULTS_URL = "https://results.example.com/"

const DARK_DATA_ROW_KEY = `Interaction Tracking Audit::button_click_tracking::0`
const DARK_DATA_STORAGE_KEY = `${RESULTS_URL}::${DARK_DATA_ROW_KEY}`

const HEALABLE_GOALS = {
  goals: [
    {
      goal_name: "E2E Click Goal",
      kpi_categories: [
        {
          kpi_category_name: "Engagement",
          kpis: [
            {
              kpi_name: "CTA Clicks",
              metrics: [
                {
                  metric_id: 201,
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
}

type HealMockOptions = {
  role?: "admin" | "editor"
  approvalEnabled?: boolean
  auditType?: "gtm" | "launch"
  deployConnected?: boolean
  /** Seed backend heal history so Rollback shows. */
  withHealHistory?: boolean
  /** Seed a pending deploy-request chip for the Dark Data row. */
  pendingRequest?: boolean
  /** Trigger-implementation fails (admin direct heal). */
  triggerFail?: boolean
  /** Delay Adobe rollback response so cancel can race (if UI allows). */
  adobeRollbackDelayMs?: number
}

type HealMockState = {
  lastDeployRequestBody: Record<string, unknown> | null
  deployRequestPosts: number
  lastTriggerBody: Record<string, unknown> | null
  triggerPosts: number
  adobeRollbackPosts: number
  adobeCancelPosts: number
  pendingRows: Array<Record<string, unknown>>
}

async function seedAuth(
  page: Page,
  role: "admin" | "editor" = "admin",
  approvalEnabled = false
) {
  const email = role === "editor" ? "e2e.editor@example.com" : TEST_USER.email
  const token = buildTestJwt({
    role,
    email,
    sub: role === "editor" ? "3" : "1",
  })
  const user = {
    ...TEST_USER,
    id: role === "editor" ? 3 : 1,
    role,
    email,
    name: role === "editor" ? "E2E Editor" : TEST_USER.name,
  }
  await page.addInitScript(
    ({ authToken, userData, approvalOn }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
      // Sync bootstrap for isApprovalEnabled() before /public/features returns.
      ;(window as { __ENV__?: Record<string, string> }).__ENV__ = {
        APPROVAL_ENABLED: approvalOn ? "true" : "false",
        VITE_APPROVAL_ENABLED: approvalOn ? "true" : "false",
      }
    },
    { authToken: token, userData: user, approvalOn: approvalEnabled }
  )
}

async function fulfill(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

function baseScenarios() {
  return [
    {
      id: 1,
      audit_id: AUDIT_ID,
      scenario_id: "page_load",
      scenario_title: "Page Load Tracking",
      category: "Interaction Tracking Audit",
      status: "PASS",
      url: RESULTS_URL,
      evidence: {},
      recommendation: "",
    },
    {
      id: 2,
      audit_id: AUDIT_ID,
      scenario_id: "button_click_tracking",
      scenario_title: "Click Tracking Missing",
      category: "Interaction Tracking Audit",
      status: "FAIL",
      url: RESULTS_URL,
      evidence: {},
      recommendation: "Add click tracking",
      interaction_filter_key: "click",
    },
    {
      id: 3,
      audit_id: AUDIT_ID,
      scenario_id: "form_warn",
      scenario_title: "Form Submit Mistracked",
      category: "Interaction Tracking Audit",
      status: "WARN",
      url: `${RESULTS_URL}about`,
      evidence: {},
      recommendation: "",
    },
  ]
}

function buildAudit(auditType: "gtm" | "launch") {
  return {
    id: AUDIT_ID,
    audit_session_id: SESSION_ID,
    project_id: PROJECT_ID,
    url: RESULTS_URL,
    overall_status: "PASS",
    status: "COMPLETED",
    health_score: 72,
    total_scenarios: 3,
    passed_scenarios: 1,
    failed_scenarios: 1,
    warning_scenarios: 1,
    created_date: "2026-08-05T10:00:00+00:00",
    recommendations: [],
    evidence_summary: {
      scan_type: "page_scan",
      completeness_status: "complete",
      completed_urls: 2,
      total_urls: 2,
      total_pages_scanned: 2,
      scanning_time: "2s",
      total_issues_found: 2,
      category_scores: { "Interaction Tracking Audit": 72 },
    },
    technical_details: {
      audit_type: auditType,
      scan_type: "page_scan",
    },
  }
}

function healHistoryEntry(auditType: "gtm" | "launch") {
  const historyKey = auditType === "gtm" ? "gtm_heal_history" : "adobe_heal_history"
  const implementationId = auditType === "gtm" ? "gtm_impl_e2e" : "adobe_impl_e2e"
  return {
    historyKey,
    details: {
      [historyKey]: [
        {
          implementation_id: implementationId,
          config_id: 9,
          completed_at: "2026-07-20T10:00:00+00:00",
          actor_email: "e2e.admin@example.com",
          row_keys: [DARK_DATA_STORAGE_KEY],
          deploy_manifest: {
            deploy_status: "completed",
            heal_context: {
              row_keys: [DARK_DATA_STORAGE_KEY],
              categories: ["Interaction Tracking Audit"],
              issue_types: ["Button / CTA"],
              scenario_ids: ["button_click_tracking"],
            },
            verification: {
              row_results: [
                {
                  storage_key: DARK_DATA_STORAGE_KEY,
                  verification_status: "verified",
                  scenario_id: "button_click_tracking",
                  category: "Interaction Tracking Audit",
                },
              ],
            },
          },
        },
      ],
      ...(auditType === "gtm"
        ? { gtm_account_id: "1", gtm_container_id: "GTM-E2E" }
        : {
            property_mode: "existing",
            property_id: "PR1234567890123456789012",
            selected_existing_property: "PR1234567890123456789012",
          }),
    },
    implementationId,
  }
}

async function installHealMocks(page: Page, options: HealMockOptions = {}) {
  await mockVendorApis(page)
  const role = options.role ?? "admin"
  const approvalEnabled = options.approvalEnabled ?? role === "editor"
  const auditType = options.auditType ?? "gtm"
  const deployConnected = options.deployConnected ?? true
  const history = options.withHealHistory ? healHistoryEntry(auditType) : null

  const state: HealMockState = {
    lastDeployRequestBody: null,
    deployRequestPosts: 0,
    lastTriggerBody: null,
    triggerPosts: 0,
    adobeRollbackPosts: 0,
    adobeCancelPosts: 0,
    pendingRows: options.pendingRequest
      ? [
          {
            id: 55,
            project_id: PROJECT_ID,
            config_id: 9,
            deployment_type: auditType === "gtm" ? "gtm" : "adobe",
            status: "pending",
            action: "heal",
            payload: { row_keys: [DARK_DATA_STORAGE_KEY] },
            payload_summary: null,
            runnable: false,
            run_status: null,
            run_completed_at: null,
            run_error: null,
            requested_by_user_id: 3,
            requested_by_email: "e2e.editor@example.com",
            requested_by_role: "editor",
            reviewed_by_user_id: null,
            reviewed_by_email: null,
            review_comment: null,
            implementation_id: null,
            available_actions: ["cancel"],
            created_at: "2026-08-05T09:00:00+00:00",
            updated_at: "2026-08-05T09:00:00+00:00",
          },
        ]
      : [],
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
            await fulfill(route, { approval_enabled: approvalEnabled })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/heal/interaction-mappings"))) {
        return false
      }
            await fulfill(route, {
              ...DEFAULT_HEAL_INTERACTION_MAPPINGS_API,
              launch_infrastructure_scenario_ids: [
                ...(DEFAULT_HEAL_INTERACTION_MAPPINGS_API.launch_infrastructure_scenario_ids || []),
                "page_load",
              ],
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/configuration/integrations/platform-status") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              platforms: {
                gtm: {
                  integration: "gtm",
                  connected: deployConnected && auditType === "gtm",
                  status: deployConnected && auditType === "gtm" ? "connected" : "disconnected",
                },
                adobe_launch: {
                  integration: "adobe_launch",
                  connected: deployConnected && auditType === "launch",
                  status: deployConnected && auditType === "launch" ? "connected" : "disconnected",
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
              details: HEALABLE_GOALS,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/complete-details") && method === "POST")) {
        return false
      }
            await fulfill(route, {
              message: "saved",
              project_id: PROJECT_ID,
              goals_count: 1,
              metrics_count: 1,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/autotag/by-project/") && method === "GET")) {
        return false
      }
            if (!deployConnected) {
              await fulfill(route, { detail: "not found" }, 404)
            return true
            }
            await fulfill(route, {
              project_id: PROJECT_ID,
              configurations: [
                {
                  id: 9,
                  implementation_id: history?.implementationId ?? null,
                  auto_tag_schema_details: history?.details ?? {
                    gtm_account_id: "1",
                    gtm_container_id: "GTM-E2E",
                  },
                },
              ],
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.endsWith("/deploy-requests") && method === "GET")) {
        return false
      }
            await fulfill(route, state.pendingRows)
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.endsWith("/deploy-requests") && method === "POST")) {
        return false
      }
            state.deployRequestPosts += 1
            state.lastDeployRequestBody = request.postDataJSON() as Record<string, unknown>
            const created = {
              id: 90 + state.deployRequestPosts,
              project_id: PROJECT_ID,
              config_id: 9,
              deployment_type: auditType === "gtm" ? "gtm" : "adobe",
              status: "pending",
              action: asString(state.lastDeployRequestBody?.action) || "heal",
              payload: state.lastDeployRequestBody?.payload || {},
              payload_summary: null,
              runnable: false,
              run_status: null,
              run_completed_at: null,
              run_error: null,
              requested_by_user_id: 3,
              requested_by_email: "e2e.editor@example.com",
              requested_by_role: "editor",
              reviewed_by_user_id: null,
              reviewed_by_email: null,
              review_comment: null,
              implementation_id: null,
              available_actions: ["cancel"],
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            }
            state.pendingRows = [created, ...state.pendingRows]
            await fulfill(route, created)
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/gtm/trigger-implementation") && method === "POST")) {
        return false
      }
            state.triggerPosts += 1
            state.lastTriggerBody = request.postDataJSON() as Record<string, unknown>
            if (options.triggerFail) {
              await fulfill(route, { detail: "Simulated GTM deploy failure" }, 500)
            return true
            }
            await fulfill(route, {
              implementation_id: "gtm_impl_heal_run",
              config_id: 9,
              status: "started",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/adobe/trigger-implementation") && method === "POST")) {
        return false
      }
            state.triggerPosts += 1
            state.lastTriggerBody = request.postDataJSON() as Record<string, unknown>
            if (options.triggerFail) {
              await fulfill(route, { detail: "Simulated Adobe deploy failure" }, 500)
            return true
            }
            await fulfill(route, {
              implementation_id: "adobe_impl_heal_run",
              config_id: 9,
              status: "started",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.match(/\/adobe\/rollback\/[^/]+\/cancel$/) && method === "POST")) {
        return false
      }
            state.adobeCancelPosts += 1
            await fulfill(route, { status: "cancelling", message: "Cancel requested" })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/adobe/rollback") && method === "POST")) {
        return false
      }
            state.adobeRollbackPosts += 1
            const delay = options.adobeRollbackDelayMs ?? 0
            if (delay > 0) {
              await new Promise((r) => setTimeout(r, delay))
            }
            await fulfill(route, {
              status: "completed",
              adobe_rollback_status: "completed",
              message: "Rolled back",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/gtm/rollback") && method === "POST")) {
        return false
      }
            await fulfill(route, {
              status: "completed",
              gtm_rollback_status: "completed",
              message: "Rolled back",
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
                  title: "Completed Site",
                  project_name: "Completed Site",
                  project_domain_url: RESULTS_URL,
                  project_analytics_tool:
                    auditType === "gtm" ? "Google Tag Manager" : "Adobe Analytics",
                  project_detected_tools:
                    auditType === "gtm" ? "Google Tag Manager" : "Adobe Analytics",
                  created_date: "2026-07-01T10:00:00+00:00",
                  audits: [buildAudit(auditType)],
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
    async ({ route, path, method, url, request }) => {
      if (!((path === "/api/projects" || path.endsWith("/projects")) && method === "GET")) {
        return false
      }
            await fulfill(route, {
              projects: [
                {
                  id: PROJECT_ID,
                  title: "Completed Site",
                  project_name: "Completed Site",
                  project_domain_url: RESULTS_URL,
                  project_analytics_tool:
                    auditType === "gtm" ? "Google Tag Manager" : "Adobe Analytics",
                  project_detected_tools:
                    auditType === "gtm" ? "Google Tag Manager" : "Adobe Analytics",
                  project_industry_id: 1,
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
              title: "Completed Site",
              project_domain_url: RESULTS_URL,
              project_industry_id: 1,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) {
        return false
      }
            await fulfill(route, buildAudit(auditType))
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
            await fulfill(route, baseScenarios())
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/(status|logs)$/.test(path) && method === "GET")) {
        return false
      }
            if (path.endsWith("/logs")) {
              await fulfill(route, { logs: [] })
            return true
            }
            await fulfill(route, {
              status: "COMPLETED",
              progress_percentage: 100,
              current_activity: "Completed",
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/?]+$/.test(path) && method === "GET")) {
        return false
      }
            await fulfill(route, buildAudit(auditType))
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

async function openHealResults(page: Page, options: HealMockOptions = {}) {
  const role = options.role ?? "admin"
  const approvalEnabled = options.approvalEnabled ?? role === "editor"
  await seedAuth(page, role, approvalEnabled)
  const state = await installHealMocks(page, options)
  await page.goto(
    `/audit?projectId=${PROJECT_ID}&auditId=${AUDIT_ID}&auditSessionId=${SESSION_ID}&skipLoading=true`
  )
  await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
    timeout: 45_000,
  })
  await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  return state
}

async function selectDarkDataRow(page: Page) {
  await page.getByRole("combobox").filter({ hasText: "All issue types" }).click()
  await page.getByRole("option", { name: /^Dark Data$/i }).click()
  const darkRow = page.getByRole("row").filter({ hasText: "Dark Data" })
  await expect(darkRow).toBeVisible()
  // Prefer the row checkbox — Select All / Auto Heal All shimmer can leave buttons unstable.
  await darkRow.locator('input[type="checkbox"]').check({ force: true })
}

async function clickToolbarHealAll(page: Page, label: RegExp) {
  // Shimmer animation marks the button as "not stable" for Playwright; force is intentional.
  await page.getByRole("button", { name: label }).click({ force: true })
}

async function confirmHealDialog(page: Page) {
  const dialog = page.getByRole("alertdialog")
  await expect(
    dialog.getByRole("heading", { name: /Request Auto Heal|Auto Heal selected issues/i })
  ).toBeVisible({ timeout: 20_000 })
  await dialog.getByRole("button", { name: /^(Send request|Proceed|Confirm & Apply)$/i }).click()
}

test.describe("Audit D2 — Heal / Rollback", () => {
  test("Heal with no selection stays disabled and does not submit", async ({ page }) => {
    const state = await openHealResults(page)

    const healNow = page.getByRole("row").filter({ hasText: "Dark Data" }).getByRole("button", {
      name: /^Heal Now$/i,
    })
    await expect(healNow).toBeVisible({ timeout: 20_000 })
    await expect(healNow).toBeDisabled()
    await expect(healNow).toHaveAttribute(
      "title",
      /Select this issue first to enable Auto Heal/i
    )
    expect(state.triggerPosts).toBe(0)
    expect(state.deployRequestPosts).toBe(0)
  })

  test("editor Request Heal creates deploy-request and shows My Requests notice", async ({
    page,
  }) => {
    const state = await openHealResults(page, {
      role: "editor",
      approvalEnabled: true,
    })

    await selectDarkDataRow(page)
    const requestHeal = page
      .getByRole("row")
      .filter({ hasText: "Dark Data" })
      .getByRole("button", { name: /^Request Heal$/i })
    await expect(requestHeal).toBeEnabled()
    await requestHeal.click()

    // Single-row path may open prerequisites first; Proceed when available.
    const blockers = page.getByRole("heading", { name: /Auto Heal prerequisites/i })
    if (await blockers.isVisible().catch(() => false)) {
      const proceed = page.getByRole("button", { name: /Proceed with GTM deploy/i })
      if (await proceed.isEnabled()) {
        await proceed.click()
      } else {
        await page.getByRole("button", { name: /^Close$/i }).click()
        await clickToolbarHealAll(page, /Request Heal for All/i)
      }
    }

    await confirmHealDialog(page)

    await expect(page.getByText(/Auto Heal request sent for approval/i)).toBeVisible({
      timeout: 15_000,
    })
    await expect(
      page.locator("p").filter({ hasText: /Auto Heal request sent/i }).getByRole("link", {
        name: "My Requests",
      })
    ).toBeVisible()
    // Row chip replaces Request Heal while the request is pending.
    await expect(
      page.getByRole("row").filter({ hasText: "Dark Data" }).getByText(/Requested/i)
    ).toBeVisible({ timeout: 15_000 })
    expect(state.deployRequestPosts).toBeGreaterThanOrEqual(1)
    expect(state.triggerPosts).toBe(0)
    expect(asString(state.lastDeployRequestBody?.action)).toBe("heal")
  })

  test("admin Heal Now opens confirm and can start deploy when connected", async ({ page }) => {
    const state = await openHealResults(page, { role: "admin", approvalEnabled: false })

    await selectDarkDataRow(page)
    await page
      .getByRole("row")
      .filter({ hasText: "Dark Data" })
      .getByRole("button", { name: /^Heal Now$/i })
      .click()

    const blockers = page.getByRole("heading", { name: /Auto Heal prerequisites/i })
    if (await blockers.isVisible().catch(() => false)) {
      const proceed = page.getByRole("button", { name: /Proceed with GTM deploy/i })
      if (await proceed.isEnabled()) {
        await proceed.click()
      } else {
        await page.getByRole("button", { name: /^Close$/i }).click()
        await clickToolbarHealAll(page, /Auto Heal All/i)
      }
    }

    await confirmHealDialog(page)

    await expect
      .poll(() => state.triggerPosts, { timeout: 20_000 })
      .toBeGreaterThanOrEqual(1)
    const keys = (state.lastTriggerBody?.row_keys || []) as string[]
    expect(keys.some((k) => k.includes("button_click_tracking"))).toBe(true)
  })

  test("Adobe heal blockers dialog gates Proceed until launch blockers clear", async ({
    page,
  }) => {
    // No covering goals → launch blockers → Proceed disabled.
    await seedAuth(page, "admin")
    await installHealMocks(page, { auditType: "launch", approvalEnabled: false })

    // Override complete-details to empty so Define Goals blockers appear.
    await page.route("http://localhost:8000/api/projects/**/complete-details**", async (route) => {
      if (route.request().method() === "GET") {
        return fulfill(route, { project_id: PROJECT_ID, details: { goals: [] } })
      }
      return fulfill(route, { message: "saved", project_id: PROJECT_ID })
    })

    await page.goto(
      `/audit?projectId=${PROJECT_ID}&auditId=${AUDIT_ID}&auditSessionId=${SESSION_ID}&skipLoading=true`
    )
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 45_000,
    })

    await selectDarkDataRow(page)
    await page
      .getByRole("row")
      .filter({ hasText: "Dark Data" })
      .getByRole("button", { name: /^Heal Now$/i })
      .click()

    await expect(page.getByRole("heading", { name: /Auto Heal prerequisites/i })).toBeVisible({
      timeout: 20_000,
    })
    await expect(
      page.getByRole("button", { name: /Proceed with Adobe Launch deploy/i })
    ).toBeDisabled()
  })

  test("failed heal shows error and does not mark verified", async ({ page }) => {
    const state = await openHealResults(page, {
      role: "admin",
      triggerFail: true,
      approvalEnabled: false,
    })

    await selectDarkDataRow(page)
    await page
      .getByRole("row")
      .filter({ hasText: "Dark Data" })
      .getByRole("button", { name: /^Heal Now$/i })
      .click()

    const blockers = page.getByRole("heading", { name: /Auto Heal prerequisites/i })
    if (await blockers.isVisible().catch(() => false)) {
      const proceed = page.getByRole("button", { name: /Proceed with GTM deploy/i })
      if (await proceed.isEnabled()) {
        await proceed.click()
      } else {
        await page.getByRole("button", { name: /^Close$/i }).click()
        await clickToolbarHealAll(page, /Auto Heal All/i)
      }
    }

    await confirmHealDialog(page)

    await expect(page.getByText(/Simulated GTM deploy failure|Failed to start/i)).toBeVisible({
      timeout: 20_000,
    })
    await expect(page.getByText(/^Verified$/i)).toHaveCount(0)
    expect(state.triggerPosts).toBeGreaterThanOrEqual(1)
  })

  test("bulk heal posts only selected eligible row keys", async ({ page }) => {
    const state = await openHealResults(page, { role: "admin", approvalEnabled: false })

    await selectDarkDataRow(page)
    await clickToolbarHealAll(page, /Auto Heal All/i)

    // Bulk path skips blockers and opens confirm directly.
    await confirmHealDialog(page)

    await expect.poll(() => state.triggerPosts, { timeout: 20_000 }).toBeGreaterThanOrEqual(1)
    const keys = (state.lastTriggerBody?.row_keys || []) as string[]
    expect(keys.length).toBeGreaterThan(0)
    expect(keys.every((k) => k.includes("button_click_tracking"))).toBe(true)
    expect(keys.some((k) => k.includes("form_warn") || k.includes("page_load"))).toBe(false)
  })

  test("editor Request Rollback files deploy-request without rolling back", async ({ page }) => {
    const state = await openHealResults(page, {
      role: "editor",
      approvalEnabled: true,
      withHealHistory: true,
    })

    await expect(page.getByRole("button", { name: /^Select Healed$/i })).toBeEnabled({
      timeout: 25_000,
    })
    await page.getByRole("button", { name: /^Select Healed$/i }).click()

    const rollbackBtn = page
      .getByRole("row")
      .filter({ hasText: "Dark Data" })
      .getByRole("button", { name: /^Request Rollback$/i })
    await expect(rollbackBtn).toBeVisible({ timeout: 15_000 })
    await expect(rollbackBtn).toBeEnabled()
    await rollbackBtn.click()

    const dialog = page.getByRole("alertdialog")
    await expect(dialog.getByRole("heading", { name: /Rollback|Request/i })).toBeVisible({
      timeout: 15_000,
    })
    await dialog.getByRole("button", { name: /^Send request$/i }).click()

    await expect(page.getByText(/Rollback request sent for approval/i)).toBeVisible({
      timeout: 15_000,
    })
    expect(state.deployRequestPosts).toBeGreaterThanOrEqual(1)
    expect(asString(state.lastDeployRequestBody?.action)).toBe("rollback")
    expect(state.adobeRollbackPosts).toBe(0)
  })
})

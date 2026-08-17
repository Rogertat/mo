import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import {
  dispatchMockRoutes,
  type MockRouteHandler,
} from "./fixtures/mock-route-dispatch"

/**
 * Domain 04 — Audit F Deep-link / resume entry.
 * Mocks backend HTTP; no live CDP / vendor / OAuth calls.
 */

const PROJECT_ID = 101
const AUDIT_ID = 1001
const SESSION_ID = "sess-deeplink-1001"
const SITE_URL = "https://deeplink.example.com/"

async function fulfill(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

async function seedAuth(page: Page) {
  const token = buildTestJwt({ role: "admin", email: TEST_USER.email, sub: "1" })
  const user = { ...TEST_USER, role: "admin" }
  await page.addInitScript(
    ({ authToken, userData }) => {
      sessionStorage.setItem("authToken", authToken)
      sessionStorage.setItem("user", JSON.stringify(userData))
      sessionStorage.setItem("loginTime", new Date().toISOString())
      sessionStorage.setItem(
        "sessionExpiry",
        new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString()
      )
    },
    { authToken: token, userData: user }
  )
}

function buildCompletedAudit(overrides: Record<string, unknown> = {}) {
  return {
    id: AUDIT_ID,
    audit_session_id: SESSION_ID,
    project_id: PROJECT_ID,
    url: SITE_URL,
    overall_status: "PASS",
    status: "COMPLETED",
    health_score: 80,
    total_scenarios: 1,
    passed_scenarios: 1,
    failed_scenarios: 0,
    warning_scenarios: 0,
    created_date: "2026-08-05T10:00:00+00:00",
    recommendations: [],
    evidence_summary: {
      scan_type: "page_scan",
      completeness_status: "complete",
      completed_urls: 1,
      total_urls: 1,
      total_pages_scanned: 1,
      scanning_time: "1s",
      total_issues_found: 0,
      category_scores: { "Interaction Tracking Audit": 80 },
    },
    technical_details: {
      audit_type: "gtm",
      scan_type: "page_scan",
    },
    ...overrides,
  }
}

type DeeplinkMockOptions = {
  /** When set, GET by-id / by-session returns this HTTP status. */
  auditFetchStatus?: number
  /** When true, unknown session ids return 404 (retriable — avoid in tests). */
  unknownSession404?: boolean
}

async function installDeeplinkMocks(page: Page, options: DeeplinkMockOptions = {}) {
  await mockVendorApis(page)
  const auditFetchStatus = options.auditFetchStatus ?? 200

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
            await fulfill(route, {
              issue_type_to_interaction: {},
              path_roots_by_interaction: {},
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/configuration/integrations/platform-status") && method === "GET")) {
        return false
      }
            await fulfill(route, {
              platforms: {
                gtm: { integration: "gtm", connected: false, status: "disconnected" },
                adobe_launch: {
                  integration: "adobe_launch",
                  connected: false,
                  status: "disconnected",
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
            await fulfill(route, { project_id: PROJECT_ID, details: { goals: [] } })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/autotag/by-project/") && method === "GET")) {
        return false
      }
            await fulfill(route, { detail: "not found" }, 404)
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
                  title: "Deeplink Site",
                  project_name: "Deeplink Site",
                  project_domain_url: SITE_URL,
                  project_analytics_tool: "Google Tag Manager",
                  project_detected_tools: "Google Tag Manager",
                  created_date: "2026-07-01T10:00:00+00:00",
                  audits: [buildCompletedAudit()],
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
                  title: "Deeplink Site",
                  project_name: "Deeplink Site",
                  project_domain_url: SITE_URL,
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
    async ({ route, path, method, url, request }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "GET")) {
        return false
      }
            await fulfill(route, {
              id: PROJECT_ID,
              title: "Deeplink Site",
              project_domain_url: SITE_URL,
            })
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) {
        return false
      }
            const id = Number(path.split("/").pop())
            if (auditFetchStatus !== 200 || id !== AUDIT_ID) {
              await fulfill(
                route,
                { detail: "Audit not found" },
                auditFetchStatus !== 200 ? auditFetchStatus : 404
              )
            return true
            }
            await fulfill(route, buildCompletedAudit())
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
            const key = path.split("/").slice(-2)[0]
            if (key !== SESSION_ID && key !== String(AUDIT_ID)) {
              await fulfill(route, [])
            return true
            }
            await fulfill(route, [
              {
                id: 1,
                audit_id: AUDIT_ID,
                scenario_id: "page_load",
                scenario_title: "Page Load Tracking",
                category: "Interaction Tracking Audit",
                status: "PASS",
                url: SITE_URL,
                evidence: {},
                recommendation: "",
              },
            ])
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
            const sessionId = path.split("/").pop() ?? ""
            if (auditFetchStatus !== 200 || sessionId !== SESSION_ID) {
              // Non-404 errors fail closed without the 60s retry loop.
              const status =
                auditFetchStatus !== 200
                  ? auditFetchStatus
                  : options.unknownSession404
                    ? 404
                    : 500
              await fulfill(route, { detail: "Audit not found" }, status)
            return true
            }
            await fulfill(route, buildCompletedAudit())
            return true
    
    },
    async ({ route, path, method, url, request }) => {
      if (!(path.includes("/audit/interaction-filters") && method === "GET")) {
        return false
      }
            await fulfill(route, { filter_keys: [] })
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
}

test.describe("Audit F — Deep-link / resume", () => {
  test("valid auditSessionId with skipLoading opens Results", async ({ page }) => {
    await seedAuth(page)
    await installDeeplinkMocks(page)

    await page.goto(
      `/audit?projectId=${PROJECT_ID}&auditId=${AUDIT_ID}&auditSessionId=${SESSION_ID}&skipLoading=true`
    )

    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
    await expect(page).toHaveURL(new RegExp(`auditSessionId=${SESSION_ID}`))
  })

  test("missing audit context opens Dashboard (no blank hang)", async ({ page }) => {
    await seedAuth(page)
    await installDeeplinkMocks(page)

    await page.goto("/audit")

    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.getByText(/Loading audit results/i)).toHaveCount(0)
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  })

  test("invalid auditId fails gracefully with Error Loading Results", async ({ page }) => {
    await seedAuth(page)
    await installDeeplinkMocks(page)

    await page.goto(`/audit?projectId=${PROJECT_ID}&auditId=99999&skipLoading=true`)

    await expect(page.getByText(/Error Loading Results/i)).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/Failed to load audit results|Audit not found/i)).toBeVisible()
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible()

    await page.getByRole("button", { name: /Back to Dashboard/i }).click()
    await expect(page.getByRole("heading", { name: "Sites & findings" })).toBeVisible({
      timeout: 20_000,
    })
  })

  test("invalid sessionId fails closed without hanging on Progress", async ({ page }) => {
    await seedAuth(page)
    // 500 is non-retriable — UI shows error instead of 60s retry loop.
    await installDeeplinkMocks(page, { auditFetchStatus: 500 })

    await page.goto(
      `/audit?projectId=${PROJECT_ID}&auditSessionId=sess-does-not-exist&skipLoading=true`
    )

    await expect(page.getByText(/Error Loading Results/i)).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible()
    await expect(page.getByLabel("Audit page progress")).toHaveCount(0)
  })

  test("GTM OAuth resume reopens connect dialog on the same Results context", async ({
    page,
  }) => {
    await seedAuth(page)
    await installDeeplinkMocks(page)

    await page.goto(
      `/audit?projectId=${PROJECT_ID}&auditId=${AUDIT_ID}&auditSessionId=${SESSION_ID}&skipLoading=true&openGtmConnect=1`
    )

    // Connect dialog resumes for this audit (credentials step when no OAuth pending).
    // Modal may inert the Results chrome, so assert the dialog first.
    await expect(page.getByRole("dialog")).toBeVisible({ timeout: 45_000 })
    await expect(
      page.getByRole("heading", { name: /Connect GTM in App Integrations/i })
    ).toBeVisible()

    // Resume flag is stripped from the URL after open; audit context remains.
    await expect
      .poll(() => page.url(), { timeout: 10_000 })
      .not.toMatch(/openGtmConnect=1/)
    await expect(page).toHaveURL(new RegExp(`auditSessionId=${SESSION_ID}`))
    await expect(page).toHaveURL(new RegExp(`projectId=${PROJECT_ID}`))

    await page.getByRole("button", { name: /^Close$/i }).click()
    await expect(page.getByRole("dialog")).toHaveCount(0)
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 20_000,
    })
  })

  test("refreshing Results URL restores the same audit context", async ({ page }) => {
    await seedAuth(page)
    await installDeeplinkMocks(page)

    const resultsUrl = `/audit?projectId=${PROJECT_ID}&auditId=${AUDIT_ID}&auditSessionId=${SESSION_ID}&skipLoading=true`
    await page.goto(resultsUrl)
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 45_000,
    })

    await page.reload()
    await expect(page.getByRole("button", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page).toHaveURL(new RegExp(`auditSessionId=${SESSION_ID}`))
    await expect(page).toHaveURL(new RegExp(`auditId=${AUDIT_ID}`))
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  })
})

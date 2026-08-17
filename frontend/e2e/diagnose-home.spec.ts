import { test, expect, type Page, type Route } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"

async function seedAuth(
  page: Page,
  role: "admin" | "editor" | "viewer" = "admin"
) {
  const email =
    role === "viewer" ? "e2e.viewer@example.com" : TEST_USER.email
  const token = buildTestJwt({ role, email, sub: role === "viewer" ? "2" : "1" })
  const user = {
    ...TEST_USER,
    id: role === "viewer" ? 2 : 1,
    role,
    email,
    name: role === "viewer" ? "E2E Viewer" : TEST_USER.name,
  }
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

type DiagnoseMockOptions = {
  /** Keep status RUNNING until cancel is posted. */
  holdUntilCancel?: boolean
}

/**
 * Backend mocks for Home Diagnose: industries, projects CRUD, quick scan lifecycle.
 */
async function installDiagnoseHomeMocks(
  page: Page,
  options: DiagnoseMockOptions = {}
) {
  await mockVendorApis(page)

  const state = {
    status: options.holdUntilCancel ? "RUNNING" : "COMPLETED",
    deletedProjectIds: [] as number[],
    cancelCalled: false,
    createdProjectId: 9001,
  }

  const fulfill = async (route: Route, body: unknown, status = 200) => {
    await route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(body),
    })
  }

  const apiHandler = async (route: Route) => {
    const req = route.request()
    const method = req.method()
    const path = new URL(req.url()).pathname

    if (path.includes("/industries") && method === "GET") {
      return fulfill(route, {
        data: [{ id: 1, name: "Other" }],
      })
    }

    if ((path.includes("/projects/") || /\/projects\/\d+/.test(path)) && method === "DELETE") {
      const idMatch = path.match(/\/projects\/(\d+)/)
      const id = idMatch ? Number(idMatch[1]) : NaN
      if (Number.isFinite(id)) {
        state.deletedProjectIds.push(id)
      }
      return fulfill(route, { success: true, message: "deleted", id })
    }

    if (path.match(/\/projects\/\d+$/) && method === "PUT") {
      return fulfill(route, {
        id: Number(path.split("/").pop()),
        project_name: "E2E Diagnosed",
        project_domain_url: "https://example.com",
        project_analytics_tool: "Adobe Analytics",
        project_detected_tools: "Adobe Analytics",
      })
    }

    if (path.endsWith("/projects") && method === "POST") {
      return fulfill(route, {
        id: state.createdProjectId,
        name: "E2E Diagnosed",
        project_name: "E2E Diagnosed",
        title: "E2E Diagnosed",
        project_domain_url: "https://example.com",
      })
    }

    if (path.endsWith("/projects") && method === "GET") {
      return fulfill(route, [])
    }

    if (path.endsWith("/quick-analytics-scan") && method === "POST") {
      return fulfill(route, {
        scan_session_id: "qs-e2e-1",
        status: "RUNNING",
      })
    }

    if (path.includes("/quick-analytics-scan/") && path.endsWith("/status")) {
      return fulfill(route, {
        scan_session_id: "qs-e2e-1",
        status: state.status,
        progress_percentage: state.status === "COMPLETED" ? 100 : 40,
        current_phase: state.status === "COMPLETED" ? "completed" : "loading",
        current_activity:
          state.status === "COMPLETED"
            ? "Stack found. Next you'll choose how deep to inspect tracking."
            : "Cookie prompt's in the way — clearing it so tags can load.",
      })
    }

    if (path.includes("/quick-analytics-scan/") && path.endsWith("/results")) {
      return fulfill(route, {
        scan_session_id: "qs-e2e-1",
        launch_container_detected: true,
        adobe_beacons_detected: true,
        gtm_detected: false,
        ga_detected: false,
        websdk_detected: false,
        tealium_detected: false,
        beacon_count: 2,
      })
    }

    if (path.includes("/quick-analytics-scan/") && path.endsWith("/cancel")) {
      state.cancelCalled = true
      state.status = "CANCELLED"
      return fulfill(route, {
        scan_session_id: "qs-e2e-1",
        status: "CANCELLED",
        message: "cancelled",
      })
    }

    return fulfill(route, {})
  }

  await page.route("http://localhost:8000/api/**", apiHandler)
  await page.route("http://127.0.0.1:8000/api/**", apiHandler)
  await page.route("http://localhost:8000/**", apiHandler)
  await page.route("http://127.0.0.1:8000/**", apiHandler)

  return state
}

test.describe("Home Diagnose", () => {
  test("happy path: Diagnose opens Configure audit wizard", async ({ page }) => {
    await seedAuth(page, "admin")
    await installDiagnoseHomeMocks(page)

    await page.goto("/")
    await expect(page.getByRole("button", { name: /^Diagnose$/i })).toBeVisible({
      timeout: 30_000,
    })

    await page.locator("#domainUrl").fill("https://example.com")
    await page.getByRole("button", { name: /^Diagnose$/i }).click()

    await expect(page.getByText("Configure audit")).toBeVisible({
      timeout: 30_000,
    })
  })

  test("Stop cancels Quick Scan and returns Diagnose to idle", async ({ page }) => {
    await seedAuth(page, "admin")
    const state = await installDiagnoseHomeMocks(page, { holdUntilCancel: true })

    await page.goto("/")
    await page.locator("#domainUrl").fill("https://example.com")
    await page.getByRole("button", { name: /^Diagnose$/i }).click()

    // Wait until the scan session is active (not just project-create loading).
    await expect(page.getByText("Cookie prompt's in the way — clearing it so tags can load.")).toBeVisible({
      timeout: 20_000,
    })

    const deleteWait = page.waitForRequest(
      (req) =>
        req.method() === "DELETE" && /\/projects\/\d+/.test(req.url()),
      { timeout: 15_000 }
    )

    await page.getByRole("button", { name: /^Stop$/i }).click()

    await deleteWait
    await expect(page.getByRole("button", { name: /^Diagnose$/i })).toBeVisible({
      timeout: 15_000,
    })
    expect(state.cancelCalled).toBe(true)
    expect(state.deletedProjectIds).toContain(9001)
  })

  test("viewer role hides Diagnose bar", async ({ page }) => {
    await seedAuth(page, "viewer")
    await installDiagnoseHomeMocks(page)

    await page.goto("/")
    await expect(page.getByText(/Website diagnostics overview/i)).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.locator("#domainUrl")).toHaveCount(0)
    await expect(page.getByRole("button", { name: /^Diagnose$/i })).toHaveCount(0)
  })

  test("invalid URL does not start Diagnose", async ({ page }) => {
    await seedAuth(page, "admin")
    await installDiagnoseHomeMocks(page)

    await page.goto("/")
    await page.locator("#domainUrl").fill("not a url")
    await page.getByRole("button", { name: /^Diagnose$/i }).click()

    await expect(
      page.getByText("URL cannot contain spaces. Enter a valid domain like example.com.", {
        exact: true,
      })
    ).toBeVisible({ timeout: 10_000 })
    await expect(page.getByRole("button", { name: /^Diagnose$/i })).toBeVisible()
    await expect(page.getByText("Configure audit")).toHaveCount(0)
  })
})

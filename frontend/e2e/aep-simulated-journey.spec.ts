import { test, expect, type Page } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/** Release 8 E2E — simulated AEP mode is visible and blocks Confirm when live bind required. */

const SIMULATED_PREVIEW = {
  preview_fingerprint: "fp-simulated-aep",
  mode: "simulated",
  live_binding_blocked: true,
  property_id: "PR1234567890123456789012",
  environment: "staging",
  nothing_to_do: false,
  headline: "This heal will add: 1 new tracking rule.",
  extension: {
    action: "reuse_existing",
    extension_id: "EX1",
    summary: "Uses the existing AEP Web SDK extension.",
  },
  datastream_binding: {
    will_bind: true,
    mode: "simulated",
    warning: true,
    live_required_error:
      "This configuration uses a real Adobe datastream, but AEP Platform access is simulated.",
    summary: "[Simulated] Would point the property's datastream at the saved Web Event dataset.",
  },
  library: { environment: "staging", summary: "Build and publish the staging library." },
  rules: [
    {
      name: "AEP Heal - Page View sendEvent",
      action: "create",
      summary: "Add tracking rule for page view.",
    },
  ],
  data_elements: [],
  skipped_scenarios: [],
  grouped_scenarios: [],
}

async function seedAdmin(page: Page) {
  const token = buildTestJwt({ sub: "1", role: "admin", email: "e2e.admin@example.com" })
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
    {
      authToken: token,
      userData: { ...TEST_USER, id: 1, role: "admin", email: "e2e.admin@example.com" },
    }
  )
}

test.describe("Release 8 simulated AEP journey", () => {
  test("preview shows Simulated banner and disables Confirm when live bind blocked", async ({
    page,
  }) => {
    test.setTimeout(120_000)
    await seedAdmin(page)
    await installE2eApiMocks(page)

    let triggerCalls = 0
    await page.route("http://localhost:8000/api/**/aep/heal-preview**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(SIMULATED_PREVIEW),
      })
    })
    await page.route("http://localhost:8000/api/**/aep/trigger-implementation**", async (route) => {
      triggerCalls += 1
      return route.fulfill({ status: 500, body: "should not trigger" })
    })
    await page.route("http://localhost:8000/api/autotag/**", async (route) => {
      if (
        route.request().url().includes("heal-preview") ||
        route.request().url().includes("trigger-implementation")
      ) {
        return route.fallback()
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          project_id: 1,
          configurations: [
            {
              id: 10,
              auto_tag_schema_details: {
                property_mode: "existing",
                selected_existing_property: "PR1234567890123456789012",
                property_id: "PR1234567890123456789012",
                x_sandbox_name: "prod",
                sandbox_name: "prod",
              },
            },
          ],
        }),
      })
    })
    await page.route("http://localhost:8000/api/analytics-presence-audit**", async (route) => {
      if (route.request().url().includes("/scenarios")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            {
              id: 1,
              audit_id: 42,
              scenario_id: "aep_page_view",
              scenario_title: "Page view",
              category: "Interaction Tracking Audit",
              status: "FAIL",
              url: "https://example.com/",
              evidence: {},
              recommendation: "Add page view",
              element_metadata: {},
            },
          ]),
        })
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: 42,
          audit_session_id: "sess-e2e-sim",
          project_id: 1,
          url: "https://example.com/",
          overall_status: "COMPLETED",
          status: "COMPLETED",
          health_score: 40,
          total_scenarios: 1,
          passed_scenarios: 0,
          failed_scenarios: 1,
          warning_scenarios: 0,
          created_date: "2026-07-20T10:00:00+00:00",
          recommendations: [],
          evidence_summary: {
            total_pages_scanned: 1,
            scanning_time: "1s",
            total_issues_found: 1,
            tags_detected: 1,
            active_tags: 1,
            failed_tags: 0,
            coverage_rate: 50,
            data_quality: 50,
            tag_load_speed: 50,
            error_rate: 0,
            category_scores: { "Interaction Tracking Audit": 40 },
          },
          technical_details: { audit_type: "aep_websdk" },
        }),
      })
    })

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-sim&skipLoading=true"
    )
    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    await page.getByRole("button", { name: "Auto Heal Now" }).click()
    await expect(page.getByText("Preview of changes")).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/Simulated AEP environment/i)).toBeVisible()
    await expect(page.getByText(/simulated in this environment/i)).toBeVisible()

    const confirm = page.getByRole("button", { name: "Confirm & Apply" })
    await expect(confirm).toBeDisabled()
    expect(triggerCalls).toBe(0)
  })
})

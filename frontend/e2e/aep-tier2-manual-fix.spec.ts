import { test, expect, type Page } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/** Release 7A E2E — Tier-2 preview shows manual fix; Confirm stays disabled. */

const TIER2_PREVIEW = {
  preview_fingerprint: "fp-tier2-manual-only",
  property_id: "PR1234567890123456789012",
  environment: "staging",
  nothing_to_do: true,
  headline:
    "This heal will make no changes — everything selected is either already healed or has no automatic fix.",
  extension: {
    action: "reuse_existing",
    extension_id: "EX1",
    summary: "Uses the existing AEP Web SDK extension.",
  },
  datastream_binding: { will_bind: false, summary: "No datastream change." },
  library: { environment: "staging", summary: "Nothing new to publish." },
  rules: [
    {
      name: "AEP Heal - De-duplicate sendEvent firing",
      action: "manual_fix_required",
      summary:
        "Manual fix required — live Tier-2 firing correction for “AEP Heal - De-duplicate sendEvent firing” (dedupe duplicate/throttle firing) is not available in this environment yet. Adjust the rule in Adobe Tags manually.",
      issue: "Duplicate AEP events firing within 1s",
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

test.describe("Release 7 AEP Tier-2 gate", () => {
  test("manual fix required preview disables Confirm & Apply", async ({ page }) => {
    test.setTimeout(120_000)
    await seedAdmin(page)
    await installE2eApiMocks(page)

    let triggerCalls = 0
    await page.route("http://localhost:8000/api/**/aep/heal-preview**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(TIER2_PREVIEW),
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
                client_id: "e2e-client",
                client_secret: "e2e-secret",
                organization_id: "e2e-org@AdobeOrg",
                company_id: "e2e-company",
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
              scenario_id: "duplicate_tracking",
              scenario_title: "Duplicate events",
              category: "Interaction Tracking Audit",
              status: "FAIL",
              url: "https://example.com/",
              evidence: {},
              recommendation: "De-duplicate firing",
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
          audit_session_id: "sess-e2e-tier2",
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
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-tier2&skipLoading=true"
    )
    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    const healNow = page.getByRole("button", { name: "Auto Heal Now" })
    await expect(healNow).toBeEnabled({ timeout: 20_000 })
    await healNow.click()

    await expect(page.getByText("Preview of changes")).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/Manual fix required/i)).toBeVisible()
    await expect(
      page.getByRole("alertdialog").getByText("MANUAL", { exact: true })
    ).toBeVisible()

    const confirm = page.getByRole("button", { name: "Confirm & Apply" })
    await expect(confirm).toBeDisabled()
    expect(triggerCalls).toBe(0)
  })
})

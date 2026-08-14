import { test, expect, type Page } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/**
 * Release 3 E2E — AEP preview-then-apply:
 * preview visible, Cancel writes nothing, Confirm sends fingerprint, stale forces refresh.
 */

const PREVIEW_BODY = {
  preview_fingerprint: "fp-e2e-stable-001",
  property_id: "PR1234567890123456789012",
  environment: "staging",
  nothing_to_do: false,
  headline: "This heal will add: 1 new tracking rule. Nothing changes until you confirm.",
  extension: {
    action: "reuse_existing",
    extension_id: "EX1",
    summary: "Uses the existing AEP Web SDK extension.",
  },
  datastream_binding: {
    will_bind: true,
    summary: "Points the datastream at the saved dataset.",
    warning: false,
  },
  library: {
    environment: "staging",
    summary: "Build and publish the staging library.",
  },
  rules: [
    {
      name: "AEP Heal - Dropdown sendEvent",
      action: "create",
      summary: "Add tracking rule for dropdown selection.",
    },
  ],
  data_elements: [
    {
      name: "AEP Heal - Dropdown XDM",
      action: "create",
      summary: "Create XDM data element.",
    },
  ],
  skipped_scenarios: ["aep_unhealable_example"],
  grouped_scenarios: [],
}

async function seedAdmin(page: Page) {
  const token = buildTestJwt({
    sub: "1",
    role: "admin",
    email: "e2e.admin@example.com",
  })
  const user = {
    ...TEST_USER,
    id: 1,
    role: "admin",
    email: "e2e.admin@example.com",
    name: "E2E Admin",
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

async function mockAepHealApis(page: Page) {
  let previewCalls = 0
  let triggerCalls = 0
  const triggerFingerprints: string[] = []
  let fingerprintForTrigger = PREVIEW_BODY.preview_fingerprint

  await page.route("http://localhost:8000/api/**/aep/heal-preview**", async (route) => {
    previewCalls += 1
    // After a stale trigger, return a refreshed fingerprint.
    if (triggerCalls >= 1) {
      fingerprintForTrigger = "fp-e2e-refreshed-002"
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ...PREVIEW_BODY,
          preview_fingerprint: fingerprintForTrigger,
          headline:
            "Refreshed plan: This heal will add: 1 new tracking rule. Nothing changes until you confirm.",
        }),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(PREVIEW_BODY),
    })
  })

  await page.route(
    "http://localhost:8000/api/**/aep/trigger-implementation**",
    async (route) => {
      triggerCalls += 1
      const body = route.request().postDataJSON() as {
        preview_fingerprint?: string
      }
      triggerFingerprints.push(String(body.preview_fingerprint ?? ""))
      if (triggerCalls === 1) {
        return route.fulfill({
          status: 409,
          contentType: "application/json",
          body: JSON.stringify({
            detail:
              "The heal plan changed since it was previewed. Close the dialog and open Preview again to review the current plan.",
          }),
        })
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          implementation_id: "aep_impl_e2e_preview",
          config_id: 10,
          status: "started",
        }),
      })
    }
  )

  await page.route("http://localhost:8000/api/autotag/**", async (route) => {
    if (route.request().url().includes("heal-preview")) {
      return route.fallback()
    }
    if (route.request().url().includes("trigger-implementation")) {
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
            implementation_id: null,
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
    const url = route.request().url()
    if (url.includes("/scenarios")) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([
          {
            id: 1,
            audit_id: 42,
            scenario_id: "aep_dropdown_tracking",
            scenario_title: "Dropdown menus",
            category: "Selection Interactions",
            status: "FAIL",
            url: "https://example.com/interactions.html",
            evidence: {},
            recommendation: "Add Web SDK sendEvent for dropdown",
            element_metadata: { selector: "#ixDropdown" },
          },
        ]),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        id: 42,
        audit_session_id: "sess-e2e-aep-42",
        project_id: 1,
        url: "https://example.com/interactions.html",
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
          category_scores: { "Selection Interactions": 40 },
        },
        technical_details: {
          audit_type: "aep_websdk",
        },
      }),
    })
  })

  return {
    getPreviewCalls: () => previewCalls,
    getTriggerCalls: () => triggerCalls,
    getTriggerFingerprints: () => triggerFingerprints,
  }
}

test.describe("Release 3 AEP preview fingerprint", () => {
  test("preview → Cancel writes nothing; Confirm sends fingerprint; stale refreshes", async ({
    page,
  }) => {
    test.setTimeout(120_000)
    await seedAdmin(page)
    await installE2eApiMocks(page)
    const counters = await mockAepHealApis(page)

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-aep-42&skipLoading=true"
    )
    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    // Row-level Auto Heal Now avoids the bouncing "Auto Heal All" control.
    const healNow = page.getByRole("button", { name: "Auto Heal Now" })
    await expect(healNow).toBeEnabled({ timeout: 20_000 })
    await healNow.click()

    await expect(page.getByText("Preview of changes")).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/1 new tracking rule/i)).toBeVisible()
    await expect(page.getByText(/aep_unhealable_example/i)).toBeVisible()

    // Cancel must not mutate Adobe (no trigger).
    await page.getByRole("button", { name: "Cancel" }).click()
    await expect(page.getByText("Preview of changes")).toHaveCount(0)
    expect(counters.getTriggerCalls()).toBe(0)

    // Reopen and Confirm — first trigger is stale 409, then refreshed preview.
    await healNow.click()
    await expect(page.getByText("Preview of changes")).toBeVisible({ timeout: 20_000 })
    const confirm = page.getByRole("button", { name: "Confirm & Apply" })
    await expect(confirm).toBeEnabled({ timeout: 15_000 })
    await confirm.click()

    await expect(page.getByText(/heal plan changed|Refreshed plan/i)).toBeVisible({
      timeout: 15_000,
    })
    await expect(confirm).toBeEnabled({ timeout: 15_000 })
    await confirm.click()

    await expect
      .poll(() => counters.getTriggerCalls(), { timeout: 20_000 })
      .toBeGreaterThanOrEqual(2)
    expect(counters.getTriggerFingerprints()[0]).toBe("fp-e2e-stable-001")
    expect(counters.getTriggerFingerprints().at(-1)).toBe("fp-e2e-refreshed-002")
    await expect(
      page.getByRole("heading", { name: /Deploy (Complete|in Progress|Failed)/i })
    ).toBeVisible({ timeout: 20_000 })
  })
})

import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/**
 * Release 6 E2E — regression surfaced after re-check removes tracking evidence.
 */
test.describe("Release 6 heal re-check regression", () => {
  test("approvals re-check shows regression and rollback guidance", async ({ page }) => {
    await installE2eApiMocks(page)

    const recheckResponses: Array<Record<string, unknown>> = []

    await page.route("http://localhost:8000/api/**", async (route) => {
      const url = route.request().url()
      if (url.includes("/deploy-requests/") && url.endsWith("/recheck") && route.request().method() === "POST") {
        const body = {
          id: 901,
          deploy_request_id: 55,
          status: "failed",
          recheck_method: "interaction_proof",
          verification_status: "PROOF_FAILED",
          regression_detected: true,
          summary: "Regression detected: aep_websdk interaction proof failed after prior verification.",
          url: "https://example.com/page",
          completed_at: "2026-07-20T12:00:00+00:00",
        }
        recheckResponses.push(body)
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) })
        return
      }
      if (url.includes("/deploy-requests/55/rechecks")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(recheckResponses),
        })
        return
      }
      if (url.includes("/deploy-requests")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([
            {
              id: 55,
              project_id: 1,
              config_id: 9,
              deployment_type: "aep",
              status: "approved",
              action: "heal",
              payload: { heal_url: "https://example.com/page" },
              payload_summary: {
                heal_url: "https://example.com/page",
                row_count: 1,
                row_keys: ["k1"],
                categories: ["Interaction Tracking Audit"],
                scenario_ids: ["click"],
                publish_environment: null,
                include_base: false,
                implementation_id: null,
              },
              runnable: true,
              run_status: "completed",
              run_completed_at: "2026-07-20T10:00:00+00:00",
              run_error: null,
              requested_by_email: "editor@example.com",
              implementation_id: "aep_impl_e2e",
              available_actions: [],
              created_at: "2026-07-20T09:00:00+00:00",
              updated_at: "2026-07-20T10:00:00+00:00",
              project_title: "Demo Project",
              project_connected: true,
            },
          ]),
        })
        return
      }
      await route.fallback()
    })

    await page.goto("/approvals")
    await expect(page.getByRole("heading", { name: /Approvals|My Requests/i })).toBeVisible({
      timeout: 30_000,
    })

    await page.getByRole("button", { name: "Re-check heal" }).click()
    await expect(page.locator(".border-red-200").getByText(/Regression detected/i)).toBeVisible({
      timeout: 15_000,
    })
    await expect(page.getByText(/Interaction proof re-check/i)).toBeVisible()
  })
})

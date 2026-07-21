import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/**
 * Release 0 smoke — open the app with a test auth fixture and reach audit results.
 * Vendor + backend HTTP are mocked; no live Adobe/Google calls.
 */
test.describe("Release 0 smoke", () => {
  test("authenticated user reaches audit results with mocked APIs", async ({ page }) => {
    await installE2eApiMocks(page)

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-42&skipLoading=true"
    )

    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByText(/Error Loading Results/i)).toHaveCount(0)
  })
})

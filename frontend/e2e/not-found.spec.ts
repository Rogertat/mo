import { test as bareTest, expect as bareExpect } from "@playwright/test"
import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/**
 * Not Found (`*` catch-all) — docs/domain/18-not-found.md
 * Auth fixture seeds a session; backend/vendor HTTP is mocked.
 */
test.describe("Not Found", () => {
  test("authenticated unknown path shows 404 card with CTAs", async ({ page }) => {
    await installE2eApiMocks(page)
    await page.goto("/this-does-not-exist")

    await expect(page.getByText("404", { exact: true })).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText("Page not found", { exact: true })).toBeVisible()
    await expect(
      page.getByText(/doesn't exist or has been moved/i)
    ).toBeVisible()
    await expect(page.getByRole("link", { name: /Back to Dashboard/i })).toBeVisible()
    await expect(page.getByRole("link", { name: /Go to Audit/i })).toBeVisible()
  })

  test("legacy /deploy redirect does not land on 404", async ({ page }) => {
    await installE2eApiMocks(page)
    await page.goto("/deploy")

    await expect(page).toHaveURL(/\/audit\/?$/, { timeout: 20_000 })
    await expect(page.getByText("Page not found", { exact: true })).toHaveCount(0)
  })

  test("Go to Audit navigates to /audit", async ({ page }) => {
    await installE2eApiMocks(page)
    await page.goto("/this-does-not-exist")
    await expect(page.getByRole("link", { name: /Go to Audit/i })).toBeVisible({
      timeout: 20_000,
    })

    await page.getByRole("link", { name: /Go to Audit/i }).click()
    await expect(page).toHaveURL(/\/audit\/?$/)
    await expect(page.getByText("Page not found", { exact: true })).toHaveCount(0)
  })

  test("Back to Dashboard navigates to home", async ({ page }) => {
    await installE2eApiMocks(page)
    await page.goto("/this-does-not-exist")
    await expect(page.getByRole("link", { name: /Back to Dashboard/i })).toBeVisible({
      timeout: 20_000,
    })

    await page.getByRole("link", { name: /Back to Dashboard/i }).click()
    await expect(page).toHaveURL(/\/(?:\?.*)?$/)
    await expect(page.getByText("Page not found", { exact: true })).toHaveCount(0)
  })

  test("browser back from 404 restores previous in-app page", async ({ page }) => {
    await installE2eApiMocks(page)
    await page.goto("/audit")
    await expect(page).toHaveURL(/\/audit\/?$/, { timeout: 20_000 })

    await page.goto("/this-does-not-exist")
    await expect(page.getByText("Page not found", { exact: true })).toBeVisible({
      timeout: 20_000,
    })

    await page.goBack()
    await expect(page).toHaveURL(/\/audit\/?$/)
    await expect(page.getByText("Page not found", { exact: true })).toHaveCount(0)
  })
})

bareTest.describe("Not Found (logged out)", () => {
  bareTest("unauthenticated unknown path redirects to login", async ({ page }) => {
    await page.goto("/this-does-not-exist")
    await bareExpect(page).toHaveURL(/\/login/, { timeout: 20_000 })
    await bareExpect(page.getByText("Page not found", { exact: true })).toHaveCount(0)
  })
})

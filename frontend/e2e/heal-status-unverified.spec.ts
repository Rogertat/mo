import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/**
 * Release 1 E2E — successful publish without proof must not look Verified.
 */
test.describe("Release 1 heal status", () => {
  test("publish without proof shows verification pending and keeps rollback", async ({ page }) => {
    await installE2eApiMocks(page)

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-42&skipLoading=true"
    )

    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    // Wait for autotag merge to persist heal history from the mocked backend.
    await expect
      .poll(async () => {
        return page.evaluate(() => {
          const raw = localStorage.getItem("audit_heal_records_1")
          if (!raw) return null
          const parsed = JSON.parse(raw) as Record<string, { implementationId?: string; rolledBack?: boolean; history?: Array<{ verificationStatus?: string; action?: string }> }>
          const record = Object.values(parsed)[0]
          return record
            ? {
                implementationId: record.implementationId,
                rolledBack: record.rolledBack === true,
                historyStatus: record.history?.find((e) => e.action === "healed")?.verificationStatus,
              }
            : null
        })
      }, { timeout: 20_000 })
      .not.toBeNull()

    const labels = await page.evaluate(() => {
      const raw = localStorage.getItem("audit_heal_records_1")
      const parsed = raw ? JSON.parse(raw) : {}
      const record = Object.values(parsed)[0] as {
        verificationStatus?: string
        implementationId?: string
        rolledBack?: boolean
        history?: Array<{ verificationStatus?: string; action?: string }>
      }
      const healed = record?.history?.find((e) => e.action === "healed")
      return {
        verificationStatus: record?.verificationStatus ?? healed?.verificationStatus ?? null,
        implementationId: record?.implementationId,
        rolledBack: record?.rolledBack === true,
      }
    })

    // No runtime proof ⇒ never Verified.
    expect(labels.verificationStatus).not.toBe("verified")
    expect(["published_unverified", null, undefined]).toContain(labels.verificationStatus)
    await expect(page.getByText(/Verification passed/i)).toHaveCount(0)

    // Rollback remains available for the published (unverified) deploy.
    expect(labels.implementationId).toBeTruthy()
    expect(labels.rolledBack).toBe(false)
  })
})

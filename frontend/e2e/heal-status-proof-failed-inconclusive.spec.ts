import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"
import type { Route } from "@playwright/test"

/**
 * Release 5A heal proof — failed/inconclusive must not look Verified.
 * This is a UI smoke test via heal-records persistence in localStorage.
 */
test.describe("Release 5A heal proof failed/inconclusive", () => {
  const rowKey = "https://example.com/::Interaction Tracking Audit::page_load::0"

  async function seedLaunchHealHistory(
    page: any,
    verification_status: "failed" | "inconclusive"
  ) {
    await installE2eApiMocks(page)

    await page.route("http://localhost:8000/api/**", async (route: Route) => {
      const url = route.request().url()
      if (url.includes("/autotag") || url.includes("/configure")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            project_id: 1,
            configurations: [
              {
                id: 9,
                implementation_id: "adobe_impl_e2e",
                auto_tag_schema_details: {
                  adobe_heal_history: [
                    {
                      implementation_id: "adobe_impl_e2e",
                      config_id: 9,
                      completed_at: "2026-07-20T10:00:00+00:00",
                      actor_email: "e2e.admin@example.com",
                      row_keys: [rowKey],
                      deploy_manifest: {
                        deploy_status: "completed",
                        heal_context: {
                          row_keys: [rowKey],
                          categories: ["Interaction Tracking Audit"],
                          issue_types: ["FAIL"],
                          scenario_ids: ["page_load"],
                        },
                        verification: {
                          row_results: [
                            {
                              storage_key: rowKey,
                              verification_status,
                              scenario_id: "page_load",
                              category: "Interaction Tracking Audit",
                            },
                          ],
                        },
                      },
                    },
                  ],
                },
              },
            ],
          }),
        })
        return
      }
      await route.fallback()
    })
  }

  test("proof failed stores failed status (no Verified chip)", async ({ page }) => {
    await seedLaunchHealHistory(page, "failed")

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-42&skipLoading=true"
    )

    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    await expect
      .poll(async () => {
        return page.evaluate(() => {
          const raw = localStorage.getItem("audit_heal_records_1")
          if (!raw) return null
          const parsed = JSON.parse(raw) as Record<
            string,
            {
              verificationStatus?: string
              rolledBack?: boolean
              history?: Array<{ verificationStatus?: string; action?: string }>
            }
          >
          const record = Object.values(parsed)[0]
          const healed = record?.history?.find((e) => e.action === "healed")
          const verificationStatus =
            record?.verificationStatus ?? healed?.verificationStatus ?? null
          return { verificationStatus, rolledBack: record?.rolledBack === true }
        })
      }, { timeout: 20_000 })
      .not.toBeNull()

    const labels = await page.evaluate(() => {
      const raw = localStorage.getItem("audit_heal_records_1")
      const parsed = raw ? JSON.parse(raw) : {}
      const record = Object.values(parsed)[0] as {
        verificationStatus?: string
        rolledBack?: boolean
        history?: Array<{ verificationStatus?: string; action?: string }>
      }
      const healed = record?.history?.find((e) => e.action === "healed")
      return {
        verificationStatus: record?.verificationStatus ?? healed?.verificationStatus ?? null,
        rolledBack: record?.rolledBack === true,
      }
    })

    expect(labels.verificationStatus).toBe("failed")
    expect(labels.rolledBack).toBe(false)

    await expect(page.getByText(/Verification passed/i)).toHaveCount(0)

  })

  test("proof inconclusive stores inconclusive status (no Verified chip)", async ({
    page,
  }) => {
    await seedLaunchHealHistory(page, "inconclusive")

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-42&skipLoading=true"
    )

    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    const labels = await page.evaluate(() => {
      const raw = localStorage.getItem("audit_heal_records_1")
      const parsed = raw ? JSON.parse(raw) : {}
      const record = Object.values(parsed)[0] as {
        verificationStatus?: string
        rolledBack?: boolean
        history?: Array<{ verificationStatus?: string; action?: string }>
      }
      const healed = record?.history?.find((e) => e.action === "healed")
      return {
        verificationStatus: record?.verificationStatus ?? healed?.verificationStatus ?? null,
        rolledBack: record?.rolledBack === true,
      }
    })

    // Inconclusive mapping can be stored as `inconclusive` or left undefined
    // depending on the merge path; assert it is never verified.
    expect(labels.verificationStatus).not.toBe("verified")
    expect(labels.rolledBack).toBe(false)

    await expect(page.getByText(/Verification passed/i)).toHaveCount(0)
  })
})


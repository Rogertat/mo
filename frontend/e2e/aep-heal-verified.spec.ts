import { test, expect } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"

/** Serialized into the browser by page.evaluate — keep self-contained. */
function readHealVerifiedFlagFromStorage(): boolean | null {
  const raw = localStorage.getItem("audit_heal_records_1")
  if (!raw) return null
  const parsed = JSON.parse(raw) as Record<
    string,
    {
      platform?: string
      verificationStatus?: string
      history?: Array<{ verificationStatus?: string }>
    }
  >
  const record = Object.values(parsed)[0]
  const healed = record?.history?.find(
    (e) => e.verificationStatus === "verified"
  )
  return record?.verificationStatus === "verified" || Boolean(healed)
}

/**
 * Release 5B E2E — AEP heal verified status persisted via backend merge (mocked).
 */
test.describe("Release 5 AEP heal proof", () => {
  test("verified AEP proof status is stored after backend merge", async ({ page }) => {
    await installE2eApiMocks(page)

    const rowKey =
      "https://example.com/::Interaction Tracking Audit::page_load::0"

    await page.route("http://localhost:8000/api/**", async (route) => {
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
                implementation_id: "aep_impl_e2e",
                auto_tag_schema_details: {
                  adobe_heal_history: [
                    {
                      implementation_id: "aep_impl_e2e",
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
                              verification_status: "verified",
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

    await page.goto(
      "/audit?projectId=1&auditId=42&auditSessionId=sess-e2e-42&skipLoading=true"
    )

    await expect(page.getByRole("button", { name: /Back to (Dashboard|Progress)/i })).toBeVisible({
      timeout: 45_000,
    })

    await expect
      .poll(async () => {
        return page.evaluate(readHealVerifiedFlagFromStorage)
      }, { timeout: 20_000 })
      .toBe(true)
  })
})

import { test, expect, type Page, type BrowserContext } from "@playwright/test"
import { buildTestJwt, TEST_USER } from "./fixtures/auth"
import { installE2eApiMocks } from "./fixtures/vendor-api"
import { DEFAULT_HEAL_INTERACTION_MAPPINGS_API } from "../lib/heal-interaction-defaults"

async function seedAuth(
  page: Page,
  role: "admin" | "editor" | "viewer",
  userId: number,
  email: string
) {
  const token = buildTestJwt({ sub: String(userId), role, email })
  const user = {
    ...TEST_USER,
    id: userId,
    role,
    email,
    name: (() => {
      if (role === "admin") return "E2E Admin"
      if (role === "editor") return "E2E Editor"
      return "E2E Viewer"
    })(),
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

type DeployRequestRow = {
  id: number
  project_id: number
  config_id: number
  deployment_type: string
  status: string
  action: string
  payload: Record<string, unknown>
  payload_summary: Record<string, unknown> | null
  runnable: boolean
  run_status: string | null
  run_completed_at: string | null
  run_error: string | null
  requested_by_user_id: number
  requested_by_email: string
  requested_by_role: string
  reviewed_by_user_id: number | null
  reviewed_by_email: string | null
  review_comment: string | null
  implementation_id: string | null
  available_actions: string[]
  created_at: string
  updated_at: string
  project_title?: string
  project_connected?: boolean
}

const HEALABLE_GOALS = {
  goals: [
    {
      goal_name: "E2E Page Load",
      kpi_categories: [
        {
          kpi_category_name: "Traffic",
          kpis: [
            {
              kpi_name: "Page Views",
              metrics: [
                {
                  metric_id: 101,
                  metric_name: "Page View",
                  events: [
                    {
                      datalayer_event_name: "pageView",
                      event_trigger_type: "pageload",
                      datalayer_paths: ["page.name"],
                    },
                  ],
                },
              ],
            },
          ],
        },
      ],
    },
  ],
}

async function mockApprovalsApi(page: Page, store: { rows: DeployRequestRow[] }) {
  await page.route("http://localhost:8000/api/heal/interaction-mappings**", async (route) => {
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...DEFAULT_HEAL_INTERACTION_MAPPINGS_API,
        launch_infrastructure_scenario_ids: [
          ...(DEFAULT_HEAL_INTERACTION_MAPPINGS_API.launch_infrastructure_scenario_ids || []),
          "page_load",
        ],
      }),
    })
  })

  await page.route("http://localhost:8000/api/projects/**/complete-details**", async (route) => {
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        project_id: 1,
        details: HEALABLE_GOALS,
      }),
    })
  })

  await page.route("http://localhost:8000/api/**/autotag**", async (route) => {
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
              client_id: "e2e-client",
              client_secret: "e2e-secret",
              organization_id: "e2e-org",
              company_id: "e2e-company",
              report_suite_dev: "rsid_dev",
              report_suite_staging: "rsid_stage",
              report_suite_prod: "rsid_prod",
            },
          },
        ],
      }),
    })
  })

  await page.route("http://localhost:8000/api/deploy-requests**", async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const method = req.method()
    const path = url.pathname

    if (method === "GET" && path.endsWith("/deploy-requests")) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(store.rows),
      })
    }

    const idMatch = path.match(/\/deploy-requests\/(\d+)(?:\/(approve|reject|cancel))?$/)
    if (!idMatch) {
      return route.fulfill({ status: 404, body: JSON.stringify({ detail: "not found" }) })
    }
    const id = Number(idMatch[1])
    const action = idMatch[2]
    const row = store.rows.find((r) => r.id === id)
    if (!row) {
      return route.fulfill({ status: 404, body: JSON.stringify({ detail: "not found" }) })
    }

    if (method === "GET" && !action) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(row),
      })
    }

    if (method === "POST" && action === "approve") {
      row.status = "approved"
      row.reviewed_by_user_id = 1
      row.reviewed_by_email = "e2e.admin@example.com"
      row.available_actions = []
      row.updated_at = new Date().toISOString()
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(row),
      })
    }

    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(row),
    })
  })

  // Heal trigger used by Approve & Run — signals deploy progress can start.
  await page.route("http://localhost:8000/api/**/trigger-implementation", async (route) => {
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        implementation_id: "adobe_impl_e2e_run",
        config_id: 10,
        status: "started",
      }),
    })
  })

  await page.route("http://localhost:8000/api/**/implementation**/status**", async (route) => {
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        implementation_id: "adobe_impl_e2e_run",
        status: "running",
        progress: 10,
        message: "Deploy in progress",
      }),
    })
  })
}

/**
 * Release 2 E2E — editor queue is visible to admin, Approve & Run starts deploy.
 */
test.describe("Release 2 approvals flow", () => {
  test("admin opens Approvals, approves, and run starts deploy progress", async ({ browser }) => {
    const store = {
      rows: [
        {
          id: 42,
          project_id: 1,
          config_id: 10,
          deployment_type: "adobe",
          status: "pending",
          action: "heal",
          payload: {
            row_keys: ["https://example.com/::row1"],
            scenario_ids: ["page_load"],
            categories: ["Interaction Tracking Audit"],
            issue_types: ["FAIL"],
            audit_type: "launch",
            heal_url: "https://example.com/",
          },
          payload_summary: {
            heal_url: "https://example.com/",
            publish_environment: null,
            categories: ["Interaction Tracking Audit"],
            scenario_ids: ["page_load"],
            row_keys: ["https://example.com/::row1"],
            row_count: 1,
            include_base: false,
            implementation_id: null,
          },
          runnable: true,
          run_status: null,
          run_completed_at: null,
          run_error: null,
          requested_by_user_id: 5,
          requested_by_email: "e2e.editor@example.com",
          requested_by_role: "editor",
          reviewed_by_user_id: null,
          reviewed_by_email: null,
          review_comment: null,
          implementation_id: null,
          available_actions: ["approve", "reject", "cancel"],
          created_at: "2026-07-20T10:00:00+00:00",
          updated_at: "2026-07-20T10:00:00+00:00",
          project_title: "E2E Project",
          project_connected: true,
        } satisfies DeployRequestRow,
      ],
    }

    const adminContext: BrowserContext = await browser.newContext()
    const adminPage = await adminContext.newPage()
    await seedAuth(adminPage, "admin", 1, "e2e.admin@example.com")
    await installE2eApiMocks(adminPage)
    await mockApprovalsApi(adminPage, store)

    await adminPage.goto("/approvals")
    await expect(adminPage.getByRole("heading", { name: "Approvals" })).toBeVisible()
    await expect(adminPage.getByText(/request #42/i)).toBeVisible()

    await adminPage.getByRole("button", { name: "Approve & Run" }).click()

    // Deploy progress dialog opens after Approve & Run starts the platform trigger.
    await expect(
      adminPage.getByRole("heading", { name: /Deploy (Complete|in Progress|Failed)/i })
    ).toBeVisible({ timeout: 20_000 })

    await adminContext.close()
  })

  test("editor My Requests route resolves and viewer has no Approve actions", async ({ browser }) => {
    const editorContext = await browser.newContext()
    const editorPage = await editorContext.newPage()
    await seedAuth(editorPage, "editor", 5, "e2e.editor@example.com")
    await installE2eApiMocks(editorPage)
    await mockApprovalsApi(editorPage, {
      rows: [
        {
          id: 7,
          project_id: 1,
          config_id: 10,
          deployment_type: "adobe",
          status: "pending",
          action: "heal",
          payload: { row_keys: ["r1"] },
          payload_summary: null,
          runnable: true,
          run_status: null,
          run_completed_at: null,
          run_error: null,
          requested_by_user_id: 5,
          requested_by_email: "e2e.editor@example.com",
          requested_by_role: "editor",
          reviewed_by_user_id: null,
          reviewed_by_email: null,
          review_comment: null,
          implementation_id: null,
          available_actions: ["cancel"],
          created_at: "2026-07-20T10:00:00+00:00",
          updated_at: "2026-07-20T10:00:00+00:00",
          project_title: "E2E Project",
          project_connected: true,
        },
      ],
    })

    await editorPage.goto("/approvals")
    await expect(editorPage.getByRole("heading", { name: "My Requests" })).toBeVisible()
    await expect(editorPage.getByRole("button", { name: "Cancel" })).toBeVisible()
    await expect(editorPage.getByRole("button", { name: "Approve & Run" })).toHaveCount(0)
    await editorContext.close()

    const viewerContext = await browser.newContext()
    const viewerPage = await viewerContext.newPage()
    await seedAuth(viewerPage, "viewer", 9, "e2e.viewer@example.com")
    await installE2eApiMocks(viewerPage)
    await viewerPage.goto("/approvals")
    await expect(viewerPage.getByText(/Viewers have read-only access/i)).toBeVisible()
    await expect(viewerPage.getByRole("button", { name: "Approve & Run" })).toHaveCount(0)
    await viewerContext.close()
  })
})

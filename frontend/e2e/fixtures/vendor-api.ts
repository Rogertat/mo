import type { Page, Route } from "@playwright/test"

/**
 * Mock Adobe / Google vendor HTTP and backend audit APIs used by the smoke path.
 * Live vendor smoke remains a separate opt-in suite and must never run in normal CI.
 */

const MOCK_AUDIT = {
  id: 42,
  audit_session_id: "sess-e2e-42",
  project_id: 1,
  url: "https://example.com/",
  overall_status: "COMPLETED",
  status: "COMPLETED",
  health_score: 72,
  total_scenarios: 1,
  passed_scenarios: 1,
  failed_scenarios: 0,
  warning_scenarios: 0,
  created_date: "2026-07-20T10:00:00+00:00",
  recommendations: [],
  evidence_summary: {
    total_pages_scanned: 1,
    scanning_time: "1s",
    total_issues_found: 0,
    tags_detected: 1,
    active_tags: 1,
    failed_tags: 0,
    coverage_rate: 100,
    data_quality: 100,
    tag_load_speed: 100,
    error_rate: 0,
    category_scores: { "Interaction Tracking Audit": 72 },
  },
  technical_details: {
    audit_type: "launch",
  },
}

const MOCK_SCENARIOS = [
  {
    id: 1,
    audit_id: 42,
    scenario_id: "page_load",
    scenario_title: "Page Load",
    category: "Interaction Tracking Audit",
    status: "PASS",
    url: "https://example.com/",
    evidence: {},
    recommendation: "",
  },
]

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

/** Block outbound Adobe / Google vendor hosts. */
export async function mockVendorApis(page: Page): Promise<void> {
  const vendorHost =
    /adobe\.io|adobelogin\.com|experience\.adobe\.com|googleapis\.com|google-analytics\.com|googletagmanager\.com|doubleclick\.net/i

  await page.route(vendorHost, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ mocked: true, vendor: "blocked-in-e2e" }),
    })
  })
}

/** Mock backend `/api/**` enough for audit results smoke. */
export async function mockBackendApis(page: Page): Promise<void> {
  const handler = async (route: Route) => {
    const url = route.request().url()
    const method = route.request().method()

    if (url.includes("/analytics-presence-audit/by-id/")) {
      return json(route, MOCK_AUDIT)
    }
    if (/\/analytics-presence-audit\/[^/?]+$/.test(new URL(url).pathname) && method === "GET") {
      return json(route, MOCK_AUDIT)
    }
    if (url.includes("/analytics-presence-audit/") && url.includes("/scenarios")) {
      return json(route, MOCK_SCENARIOS)
    }
    if (url.includes("/analytics-presence-audit") && method === "GET") {
      return json(route, [MOCK_AUDIT])
    }
    if (url.includes("/autotag") || url.includes("/configure")) {
      return json(route, {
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
                  row_keys: [
                    "https://example.com/::Interaction Tracking Audit::page_load::0",
                  ],
                  deploy_manifest: {
                    deploy_status: "completed",
                    heal_context: {
                      row_keys: [
                        "https://example.com/::Interaction Tracking Audit::page_load::0",
                      ],
                      categories: ["Interaction Tracking Audit"],
                      issue_types: ["FAIL"],
                    },
                    // No verification / proof block — publish without proof.
                  },
                },
              ],
            },
          },
        ],
      })
    }
    if (url.includes("/heal/interaction-mappings")) {
      return json(route, {
        issue_type_to_interaction: {},
        path_roots_by_interaction: {},
      })
    }
    if (url.includes("/projects")) {
      return json(route, [
        {
          id: 1,
          title: "E2E Project",
          project_name: "E2E Project",
          project_domain_url: "https://example.com/",
          project_url: "https://example.com/",
        },
      ])
    }
    if (url.includes("/login") || url.includes("/me") || url.includes("/users/me")) {
      return json(route, {
        access_token: "unused",
        user: {
          id: 1,
          name: "E2E Admin",
          email: "e2e.admin@example.com",
          role: "admin",
        },
      })
    }

    // Default: empty success so unrelated polls do not fail the smoke.
    return json(route, {})
  }

  // Only mock the backend API host — never `**/api/**` on the Vite origin
  // (that also matches frontend modules under `/src/lib/api/...`).
  await page.route("http://localhost:8000/api/**", handler)
  await page.route("http://127.0.0.1:8000/api/**", handler)
  await page.route("http://localhost:8000/**", handler)
  await page.route("http://127.0.0.1:8000/**", handler)
}

export async function installE2eApiMocks(page: Page): Promise<void> {
  await mockVendorApis(page)
  await mockBackendApis(page)
}

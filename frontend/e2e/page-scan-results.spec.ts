import { test, expect } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import type { Page, Route } from "@playwright/test"

/**
 * Phase 8 — Page Scan results UI (mocked backend).
 * Asserts selected-pages summary + partial coverage messaging.
 */

const PAGE_SCAN_AUDIT = {
  id: 88,
  audit_session_id: "sess-page-scan-88",
  project_id: 1,
  url: "https://example.com/",
  overall_status: "COMPLETED",
  status: "COMPLETED",
  health_score: 60,
  total_scenarios: 1,
  passed_scenarios: 1,
  failed_scenarios: 0,
  warning_scenarios: 0,
  created_date: "2026-07-30T10:00:00+00:00",
  recommendations: [],
  evidence_summary: {
    scan_type: "page_scan",
    completeness_status: "partial",
    validation_status: "not_run",
    exact_validation_run: false,
    page_scan_disclaimer:
      "Runtime browser assessment of the pages you selected only. This is not a full-site Deep Scan.",
    coverage_summary: {
      scan_type: "page_scan",
      urls_declared: 2,
      urls_checked: 1,
      urls_failed: 1,
      completeness_status: "partial",
    },
    category_scores: { "Interaction Tracking Audit": 60 },
  },
  technical_details: {
    scan_type: "page_scan",
    bfs_skipped: true,
    page_scan_pipeline: "cdp_direct",
    requested_urls: ["https://example.com/", "https://example.com/about"],
    successful_urls: ["https://example.com/"],
    failed_urls: ["https://example.com/about"],
    page_scan_outcomes: [
      { url: "https://example.com/", ok: true, scenario_count: 1, mode: "stub_no_browser" },
      { url: "https://example.com/about", ok: false, scenario_count: 0, mode: "cdp_error" },
    ],
  },
}

const PAGE_SCAN_SCENARIOS = [
  {
    id: 1,
    audit_id: 88,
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

async function installPageScanMocks(page: Page) {
  await mockVendorApis(page)
  await page.route("**/api/**", async (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (url.includes("/analytics-presence-audit/by-id/")) {
      return json(route, PAGE_SCAN_AUDIT)
    }
    if (/\/analytics-presence-audit\/[^/?]+$/.test(new URL(url).pathname) && method === "GET") {
      return json(route, PAGE_SCAN_AUDIT)
    }
    if (url.includes("/scenarios")) {
      return json(route, PAGE_SCAN_SCENARIOS)
    }
    if (url.includes("/projects/") && method === "GET") {
      return json(route, {
        id: 1,
        name: "E2E Page Scan Project",
        status: "active",
        url: "https://example.com/",
      })
    }
    return json(route, { ok: true })
  })
}

test.describe("Phase 8 Page Scan UI", () => {
  test("renders Page Scan summary with partial selected-page coverage", async ({ page }) => {
    await installPageScanMocks(page)

    await page.goto(
      "/audit?projectId=1&auditId=88&auditSessionId=sess-page-scan-88&skipLoading=true"
    )

    await expect(page.getByText(/Page Scan — selected pages only/i)).toBeVisible({
      timeout: 45_000,
    })
    await expect(page.getByText(/Selected pages only/i)).toBeVisible()
    await expect(page.getByText(/Partial results/i)).toBeVisible()
    await expect(page.getByText(/Per-page coverage/i)).toBeVisible()
    await expect(page.getByText(/https:\/\/example\.com\/about/i)).toBeVisible()
  })
})

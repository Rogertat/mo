import { test, expect } from "./fixtures/auth"
import { mockVendorApis } from "./fixtures/vendor-api"
import type { Page, Route } from "@playwright/test"

/**
 * Phase 9 — Tag Scan results UI (mocked backend).
 * Mirrors page-scan-results.spec.ts: configuration assessment + badges.
 */

const TAG_SCAN_AUDIT = {
  id: 91,
  audit_session_id: "sess-tag-scan-91",
  project_id: 1,
  url: "https://example.com/",
  overall_status: "COMPLETED",
  status: "COMPLETED",
  health_score: 70,
  total_scenarios: 2,
  passed_scenarios: 1,
  failed_scenarios: 1,
  warning_scenarios: 0,
  created_date: "2026-07-30T10:00:00+00:00",
  recommendations: [],
  evidence_summary: {
    scan_type: "tag_scan",
    completeness_status: "partial",
    validation_status: "issues_found",
    validation_issue_count: 1,
    exact_validation_run: true,
    exact_validation_pass: false,
    tag_scan_disclaimer:
      "Configuration assessment only — does not prove tags fired on live pages.",
    coverage_summary: {
      scan_type: "tag_scan",
      completeness_status: "partial",
      container_files_checked: 1,
      container_files_fetched: 1,
      container_files_failed: 0,
      platforms_detected_display: ["Adobe Launch"],
      launch_rules_found: 3,
      xdr_items_mapped: 1,
      xdr_items_missing: 1,
      exact_validation_run: true,
      exact_validation_pass: false,
    },
  },
  technical_details: {
    scan_type: "tag_scan",
    tag_scan: {
      mapping: {
        platform: "launch",
        items: [],
      },
    },
  },
}

const TAG_SCAN_SCENARIOS = [
  {
    id: 1,
    audit_id: 91,
    scenario_id: "tag_mapped",
    scenario_title: "Mapped XDR item",
    category: "Tag Scan",
    status: "PASS",
    url: "https://example.com/",
    evidence: {},
    recommendation: "",
  },
  {
    id: 2,
    audit_id: 91,
    scenario_id: "tag_missing",
    scenario_title: "Missing XDR item",
    category: "Tag Scan",
    status: "FAIL",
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

async function installTagScanMocks(page: Page) {
  await mockVendorApis(page)
  await page.route("**/api/**", async (route) => {
    const url = route.request().url()
    const method = route.request().method()
    if (url.includes("/analytics-presence-audit/by-id/")) {
      return json(route, TAG_SCAN_AUDIT)
    }
    if (/\/analytics-presence-audit\/[^/?]+$/.test(new URL(url).pathname) && method === "GET") {
      return json(route, TAG_SCAN_AUDIT)
    }
    if (url.includes("/scenarios")) {
      return json(route, TAG_SCAN_SCENARIOS)
    }
    if (url.includes("/projects/") && method === "GET") {
      return json(route, {
        id: 1,
        name: "E2E Tag Scan Project",
        status: "active",
        url: "https://example.com/",
      })
    }
    return json(route, { ok: true })
  })
}

test.describe("Phase 9 Tag Scan UI", () => {
  test("renders Tag Scan summary with configuration disclaimer", async ({ page }) => {
    await installTagScanMocks(page)

    await page.goto(
      "/audit?projectId=1&auditId=91&auditSessionId=sess-tag-scan-91&skipLoading=true"
    )

    await expect(page.getByText(/Tag Scan — configuration assessment/i)).toBeVisible({
      timeout: 45_000,
    })
    await expect(
      page.getByText(/does not prove tags fired on live pages/i)
    ).toBeVisible()
    await expect(page.getByText(/Completeness:/i)).toBeVisible()
    await expect(page.getByText(/Validation:/i)).toBeVisible()
  })
})

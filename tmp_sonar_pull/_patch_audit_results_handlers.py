"""Patch installAuditResultsMocks apiHandler in audit.spec.ts."""
from pathlib import Path

path = Path("frontend/e2e/audit.spec.ts")
src = path.read_text(encoding="utf-8")

# Second apiHandler is inside installAuditResultsMocks
# Find by unique preceding context
anchor = "  const scenariosForPoll = () => {"
a = src.find(anchor)
if a < 0:
    raise SystemExit("scenariosForPoll not found")
marker_start = "  const apiHandler = async (route: Route) => {\n    const req = route.request()"
idx = src.find(marker_start, a)
if idx < 0:
    raise SystemExit("results apiHandler not found")
route_mark = '  await page.route("http://localhost:8000/api/**", apiHandler)'
idx_end = src.find(route_mark, idx)
if idx_end < 0:
    raise SystemExit("results apiHandler end not found")

new_api = r'''  const coverageSummaryForMode = () => {
    if (mode === "tag_draft") {
      return {
        scan_type: "tag_scan",
        completeness_status: "partial",
        draft_metric_count: 2,
      }
    }
    if (mode === "page_partial") {
      return {
        scan_type: "page_scan",
        completeness_status: "partial",
        urls_declared: 2,
        urls_checked: 1,
        urls_failed: 1,
      }
    }
    return undefined
  }

  // rebuild buildAudit coverage via helper (keeps prior behavior)
  const _origBuildAudit = buildAudit
  void _origBuildAudit

  const resultsHandlers: MockRouteHandler[] = [
    async ({ route, path }) => {
      if (!(path.includes(".") && !path.includes("/api/"))) return false
      await route.continue()
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/audit/interaction-filters") && method === "GET")) return false
      await fulfill(route, INTERACTION_FILTERS_PAYLOAD)
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/configuration/integrations/platform-status") && method === "GET")) {
        return false
      }
      await fulfill(route, {
        platforms: {
          gtm: {
            integration: "gtm",
            connected: deployConnected,
            status: deployConnected ? "connected" : "disconnected",
          },
          adobe_launch: {
            integration: "adobe_launch",
            connected: deployConnected,
            status: deployConnected ? "connected" : "disconnected",
          },
          adobe_experience_platform: {
            integration: "adobe_experience_platform",
            connected: false,
            status: "disconnected",
          },
        },
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/autotag/by-project/") && method === "GET")) return false
      if (!deployConnected) {
        await fulfill(route, { detail: "not found" }, 404)
        return true
      }
      await fulfill(route, {
        project_id: projectId,
        configurations: [
          {
            id: 9,
            implementation_id: "gtm_impl_e2e",
            auto_tag_schema_details: { gtm_account_id: "1", gtm_container_id: "GTM-E2E" },
          },
        ],
      })
      return true
    },
    async ({ route, path, method, request }) => {
      if (!(path.includes("/complete-details/from-tag-scan-draft") && method === "POST")) {
        return false
      }
      state.draftSaveCalls += 1
      state.lastDraftBody = request.postDataJSON()
      await fulfill(route, {
        message: "Tag Scan draft blueprint saved as project complete details",
        project_id: projectId,
        goals_count: 1,
        metrics_count: 2,
        xdr_status_updated: true,
        source: "tag_scan_draft",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/dashboard") && method === "GET")) {
        return false
      }
      await fulfill(route, {
        count: 1,
        total_records: 1,
        total_pages: 1,
        page: 1,
        page_size: 10,
        projects: [
          {
            id: projectId,
            title: "Completed Site",
            project_name: "Completed Site",
            project_domain_url: "https://results.example.com/",
            project_analytics_tool: "Google Tag Manager",
            project_detected_tools: "Google Tag Manager",
            created_date: "2026-07-01T10:00:00+00:00",
            audits: [buildAudit()],
          },
        ],
        summary: {
          completed: 1,
          completed_this_month: 1,
          yet_to_start: 0,
          cancelled: 0,
          cancelled_this_quarter: 0,
          action_needed: 0,
        },
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!((path === "/api/projects" || path.endsWith("/projects")) && method === "GET")) {
        return false
      }
      await fulfill(route, {
        projects: [
          {
            id: projectId,
            title: "Completed Site",
            project_name: "Completed Site",
            project_domain_url: "https://results.example.com/",
            project_analytics_tool: "Google Tag Manager",
            project_detected_tools: "Google Tag Manager",
            created_date: "2026-07-01T10:00:00+00:00",
            audits: [],
          },
        ],
        count: 1,
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/projects\/\d+$/.test(path) && method === "GET")) return false
      await fulfill(route, {
        id: projectId,
        title: "Completed Site",
        project_domain_url: "https://results.example.com/",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(path.includes("/analytics-presence-audit/by-id/") && method === "GET")) return false
      await fulfill(route, buildAudit())
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/scenarios$/.test(path) && method === "GET")) {
        return false
      }
      await fulfill(route, scenariosForPoll())
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/]+\/(status|logs)$/.test(path) && method === "GET")) {
        return false
      }
      if (path.endsWith("/logs")) {
        await fulfill(route, { logs: [{ message: "live", timestamp: new Date().toISOString() }] })
        return true
      }
      await fulfill(route, {
        status: mode === "live" ? "RUNNING" : "COMPLETED",
        progress_percentage: mode === "live" ? 50 : 100,
        current_activity: mode === "live" ? "Auditing" : "Completed",
      })
      return true
    },
    async ({ route, path, method }) => {
      if (!(/\/analytics-presence-audit\/[^/?]+$/.test(path) && method === "GET")) return false
      await fulfill(route, buildAudit())
      return true
    },
    async ({ route, path }) => {
      if (!path.includes("/heal/interaction-mappings")) return false
      await fulfill(route, {
        issue_type_to_interaction: {},
        path_roots_by_interaction: {},
      })
      return true
    },
  ]

  const apiHandler = async (route: Route) => {
    if (await dispatchMockRoutes(route, resultsHandlers)) return
    await fulfill(route, { ok: true })
  }

'''

# Also simplify buildAudit coverage_summary IIFE if still present
old_coverage = '''        coverage_summary: (() => {
          if (mode === "tag_draft") {
            return {
                scan_type: "tag_scan",
                completeness_status: "partial",
                draft_metric_count: 2,
              }
          }
          if (mode === "page_partial") {
            return {
                  scan_type: "page_scan",
                  completeness_status: "partial",
                  urls_declared: 2,
                  urls_checked: 1,
                  urls_failed: 1,
                }
          }
          return undefined
        })(),'''

# Insert helper before buildAudit and replace coverage - do this first on original section
build_audit_idx = src.find("  const buildAudit = () => {", a)
if build_audit_idx > 0 and old_coverage in src:
    helper = '''  const coverageSummaryForMode = () => {
    if (mode === "tag_draft") {
      return {
        scan_type: "tag_scan",
        completeness_status: "partial",
        draft_metric_count: 2,
      }
    }
    if (mode === "page_partial") {
      return {
        scan_type: "page_scan",
        completeness_status: "partial",
        urls_declared: 2,
        urls_checked: 1,
        urls_failed: 1,
      }
    }
    return undefined
  }

'''
    src = src.replace(old_coverage, "        coverage_summary: coverageSummaryForMode(),", 1)
    src = src[:build_audit_idx] + helper + src[build_audit_idx:]
    # re-find apiHandler after edits
    a = src.find(anchor)
    idx = src.find(marker_start, a)
    idx_end = src.find(route_mark, idx)

# Remove unused helper from new_api (coverage already inlined before buildAudit)
new_api = new_api.replace(
    """  const coverageSummaryForMode = () => {
    if (mode === "tag_draft") {
      return {
        scan_type: "tag_scan",
        completeness_status: "partial",
        draft_metric_count: 2,
      }
    }
    if (mode === "page_partial") {
      return {
        scan_type: "page_scan",
        completeness_status: "partial",
        urls_declared: 2,
        urls_checked: 1,
        urls_failed: 1,
      }
    }
    return undefined
  }

  // rebuild buildAudit coverage via helper (keeps prior behavior)
  const _origBuildAudit = buildAudit
  void _origBuildAudit

  const resultsHandlers""",
    "  const resultsHandlers",
)

src = src[:idx] + new_api + src[idx_end:]
path.write_text(src, encoding="utf-8")
print("patched installAuditResultsMocks")

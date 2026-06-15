# Module 1: GTM Analytics Audit

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Parent:** [GTM-Features-Overview.md](./GTM-Features-Overview.md)

---

## 1. Overview and Purpose

The GTM Analytics Audit is a **Playwright-based, GA4-focused audit** that scans live web pages and reports whether Google Tag Manager, GA4, forms, CTAs, scroll depth, and error pages are tracked correctly.

It runs when the user selects **Google Tag Manager (GTM)** as the audit type on the Audit page (`frontend/app/audit/page.tsx`). The backend receives `audit_type: "gtm"` and routes to `AdvancedAnalyticsAuditEngine` with `audit_type="gtm"`.

**Purpose:** Produce actionable FAIL/WARN/PASS scenarios that feed the Audit Results UI and, later, Auto-Heal.

**Scope:** Read-only observation — no GTM API calls during audit.

---

## 2. End-to-End Functionality Flow

```
Audit Page (auditType = "gtm")
    │
    ▼
POST audit start  →  audit_type: "gtm"
    │
    ▼
ComprehensiveAuditService
    ├── URL crawl (depth: quick / standard / deep)
    ├── Concurrent per-URL tasks (shared Playwright browser)
    └── Live persist after each URL completes
    │
    ▼
AdvancedAnalyticsAuditEngine (audit_type = "gtm")
    ├── Collect GA4 hits from network (/collect, /g/collect, /mp/collect)
    ├── GTM presence + dataLayer validation
    ├── Form interaction checks
    ├── CTA click checks
    ├── Scroll depth analysis
    ├── Console error detection
    ├── GA4 core rules (page_view, duplicates, parameters)
    └── 404 page tagging (base URL only)
    │
    ▼
Audit Results UI (audit-results-real.tsx)
    └── Group by URL → category → scenario rows
```

### Per-URL Engine Sequence

From `backend/services/advanced_analytics_audit_engine.py`:

1. Navigate and capture GA4 hits (`_collect_ga4_hits_only`)
2. Tag presence + library validation (before navigation changes context)
3. Form checks → CTA checks → scroll depth
4. Console error scenarios
5. GA4 core scenarios from all captured hits
6. 404 tracking (base URL only)
7. Weighted health score and live DB persist

---

## 3. Operations and Execution Process

| Phase | What happens |
|--------|----------------|
| **Launcher detection** | Optional pre-scan detects Adobe vs GTM on the site |
| **Browser init** | Shared Playwright browser/context for parallel URL audits |
| **Network capture** | Intercepts GA4 collect hits and GTM script loads (`gtm.js`) |
| **DOM probes** | GTM presence via script tags, inline snippets, `window.google_tag_manager`, `dataLayer` |
| **Interaction simulation** | Form focus/start, CTA clicks, scroll milestones, 404 page checks |
| **Scoring** | Weighted health score; `overall_status` COMPLETED if score ≥ 60 |
| **Live persistence** | Each URL's scenarios written immediately for streaming UI |

### Key Scenario IDs

| Scenario ID | Checks |
|-------------|--------|
| `gtm_tag_presence` | GTM script / container in DOM |
| `gtm_library_validation` | `dataLayer` initialization and GTM runtime |
| `ga4_page_view_coverage` | `page_view` on every scanned page |
| `gtm_form_start` | Form start GA4 event on form pages |
| `gtm_cta_tracking` | CTA click events |
| `gtm_cta_tracking_missing` | Untracked buttons |
| `gtm_cta_scroll_event_name_mismatch` | CTA mislabeled as scroll |
| `scroll_depth_tracking` | 25/50/75/100% scroll milestones |
| `page404_error_tagging` | 404/error page events |
| `gtm_error_detection` | Browser console JS errors affecting tracking |
| `ga4_duplicate_events` | Duplicate event firing |
| `ga4_events_without_parameters` | Events missing context parameters |
| `ga4_multiple_properties` | Multiple measurement IDs |

---

## 4. Configuration and Setup Details

| Setting | Location | Effect |
|---------|----------|--------|
| Audit type `gtm` | Audit page dialog | Routes to GTM/GA4 engine |
| Audit depth | Quick / Standard / Deep | Number of URLs crawled |
| Session storage | `audit_type_by_session_id` | Preserves type when navigating to results |
| Johari filter | Audit Results UI | Filters visible rows (FAIL/WARN/PASS) |
| Playbook | `frontend/lib/gtm-audit-playbook.ts` | Business impact and fix recommendations |

**No GTM credentials required** to run an audit.

### Audit Type Mapping (Frontend → Backend)

| Frontend `AuditType` | Backend `audit_type` |
|---------------------|----------------------|
| `gtm` | `gtm` |
| `adobe_launch` | `launch` |
| `aep_websdk` | `aep_websdk` |

---

## 5. Backend Processing and Data Handling

| Component | Responsibility |
|-----------|----------------|
| `ComprehensiveAuditService` | Orchestrates crawl, concurrency, cancellation, live DB persist |
| `AdvancedAnalyticsAuditEngine` | GTM-specific Playwright logic when `audit_type == "gtm"` |
| `gtm_data_layer_service.py` | In-page JS probe: `gtm.js`, `dataLayer`, `google_tag_manager` |
| `gtm_validation_service.py` | Post-crawl validation against expected GTM/GA4 patterns |
| Audit DB tables | Scenarios, session logs, audit metadata |

### Scenario Record Shape

```json
{
  "scenario_id": "gtm_form_start",
  "scenario_title": "Form Start Tracking",
  "status": "FAIL",
  "evidence": ["No form_start GA4 hit captured"],
  "details": "...",
  "recommendation": "...",
  "source_url": "https://example.com/contact"
}
```

### Data Captured Per URL

- GA4 hits (event names, parameters, measurement IDs)
- GTM script requests
- Console issues (`gtm_console_issues`)
- Interaction evidence (form/CTA/scroll)

---

## 6. APIs, Services, and Integrations

| Component | Role |
|-----------|------|
| Audit start API | Kicks off crawl + engine via `ComprehensiveAuditService` |
| WebSocket / polling | Real-time audit progress |
| Playwright | Browser automation |
| GA4 network endpoints | Hit validation (`google-analytics.com`, regional hosts) |
| `gtm-audit-playbook.ts` | Frontend enrichment for exports and UI copy |

**No external GTM API** is used during audit.

---

## 7. Error Handling and Recovery

| Mechanism | Behavior |
|-----------|----------|
| **Cancellation** | `_is_audit_cancelled(audit_session_id)` checked between phases; browser cleaned up |
| **404 timeout** | FAIL scenario still appended so exports have a visible row |
| **False negatives avoided** | GTM presence checked immediately after initial load, before CTA navigation |
| **Partial URL failure** | Per-URL tasks fail independently; other URLs continue |

---

## 8. Real-Time Usage Examples

### Example A — Missing GTM Container

1. User runs GTM audit on `https://shop.example.com`
2. Engine finds no `gtm.js`, empty `dataLayer`
3. Results: `gtm_tag_presence` = **FAIL**, `gtm_library_validation` = **FAIL**
4. UI shows playbook: *"Add GTM snippet to every page template…"*
5. Row is selectable for Auto-Heal once GTM is connected on the site

### Example B — Form Start Not Firing

1. Audit loads `/apply-now`, simulates form interaction
2. No `form_start` in captured GA4 hits
3. `gtm_form_start` = **FAIL** under **Form & Engagement Tracking Audit**
4. User selects row → Auto-Heal deploys `form_start` tag (see [Auto-Heal.md](./Auto-Heal.md))

### Example C — Live Results While Audit Runs

1. User opens Audit Results with `isLive=true`
2. First URL completes → scenarios appear immediately
3. Remaining URLs stream in as each finishes

---

## 9. Logs, Monitoring, and Debugging

| Where | What to inspect |
|-------|-----------------|
| `AuditLogger` / audit session logs | Per-URL progress, scenario counts |
| Browser console capture | `gtm_console_issues` for JS errors |
| `ga4_hits` in engine | Raw captured beacons per URL |
| Frontend live mode | `isLive` on Audit Results streams as URLs complete |
| Export / Excel | Scenario rows with `scenario_id`, evidence, recommendations |

**Debug checklist:**

1. Compare browser Network tab GA4 hits with `self.ga4_hits` in the engine
2. Check if consent banners block GTM before interaction phases run
3. Verify `audit_type: "gtm"` in stored `technical_details`

---

## 10. Dependencies, Limitations, and Edge Cases

### Dependencies

- Playwright + Chromium
- Network access to target URLs
- Cookie/consent handling (`_apply_tracking_consent_cookies`)

### Limitations

- Single-browser-session interactions may miss SPA route changes unless crawled separately
- Ad blockers / consent banners can cause false FAIL on tag presence
- CTA audit capped at 300s timeout
- Audit observes behavior; it does **not** modify GTM

### Edge Cases

- Multiple GA4 measurement IDs → `ga4_multiple_properties` WARN
- CTA clicks mislabeled as scroll → `gtm_cta_scroll_event_name_mismatch`
- Johari filter on Audit Results hides rows from heal selection unless filter includes FAIL/WARN

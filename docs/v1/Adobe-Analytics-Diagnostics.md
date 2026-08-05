# Module 1: Adobe Analytics Diagnostics

**Version:** 1.2.0  
**Date:** 2026-06-11  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

> **Launch first:** **Adobe Launch** diagnostics (`audit_type=launch`) are production-ready and are the **first priority** for the full outcome loop. AEP Web SDK diagnostics are supported but Auto-Heal for AEP is deferred. See [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md).

> **Dynamic diagnostics:** Scenario rows, evidence, recommendations, and form scenarios are **generated per URL, per form, and per phase** at audit runtime — not from static templates. Auto-Heal must consume these dynamic IDs. See [Adobe-Auto-Heal.md §1.1](./Adobe-Auto-Heal.md#11-dynamic-vs-static-response-model).

---

## 1. Overview and Purpose

**Adobe Analytics Diagnostics** is the product name for the audit workflow that loads live pages in Playwright, observes Adobe tracking signals (network beacons, JavaScript objects, user interactions), and produces weighted PASS/WARN/FAIL scenarios.

Two audit modes share the same Audit Results UI but use different engines:

| Mode | Engine | Primary signals |
|------|--------|-----------------|
| **Adobe Launch** | `AdvancedAnalyticsAuditEngine` (`audit_type=launch`) | `/b/ss/` beacons, `s` / AppMeasurement, Launch `launch-*.min.js`, `_satellite` |
| **AEP Web SDK** | `AepWebSdkAuditEngine` | `window.alloy`, Edge `/interact` / `/ee`, XDM payloads, datastream config ID |

**Purpose:** Diagnose implementation gaps (missing Launch, missing beacons, broken form/CTA tracking, scroll depth, 404 tagging) without modifying Adobe configurations.

**Scope:** Read-only — no Adobe Reactor or AEP API calls during audit.

---

## 2. End-to-End Functionality Flow

```
Audit Page
    │
    ├─ User selects "Adobe Launch" or "AEP Web SDK"
    ├─ User selects depth (quick / standard / deep)
    │
    ▼
POST audit start  →  audit_type: "launch" | "aep_websdk"
    │
    ▼
ComprehensiveAuditService
    ├── URL crawl (normalized, deduplicated)
    ├── Concurrent per-URL tasks (shared Playwright browser + isolated context)
    ├── WebSocket + audit logger streaming
    └── _persist_completed_url_live() after each URL
    │
    ▼
Engine selection (_process_url_batch)
    ├── aep_websdk → AepWebSdkAuditEngine.run_comprehensive_audit()
    └── launch / gtm / default → AdvancedAnalyticsAuditEngine
         (Adobe Launch path when audit_type ≠ "gtm")
    │
    ▼
Audit Results UI (audit-results-real.tsx)
    └── Group by URL → PRD category → scenario rows
```

### Adobe Launch per-URL sequence

From `advanced_analytics_audit_engine.py`:

1. Initialize Playwright (stealth context, consent cookies)
2. `_detect_adobe_analytics(url)` — network + DOM detection
3. Optional retry if anti-bot / challenge interstitial detected
4. `_run_cta_tracking_analysis` (timeout 300s)
5. `_run_form_tracking_analysis`
6. `_run_scroll_depth_analysis` (mode `adobe_launch`)
7. `_run_404_tracking_analysis` (base URL only)
8. `_reconcile_late_detection_signals` — merge evidence from interaction phases
9. `_generate_scenario_results` + append CTA/form/404 scenarios
10. `_calculate_weighted_score` — PRD category weights
11. Persist scenarios with `source_url`, `url_index`

### AEP Web SDK per-URL sequence

From `aep_websdk_audit_engine.py`:

1. Initialize Playwright
2. `_detect_aep_websdk(url)` — alloy poll, `/interact`/`/ee`, config ID, XDM classification
3. CTA analysis (`cta_tracking_engine`, Web SDK mode)
4. Form analysis (`form_tracking_engine`)
5. Scroll depth (`scroll_depth_analyzer`, `audit_mode="aep_websdk"`)
6. 404 analysis (`page404_tracking_engine`, `audit_mode="aep"`)
7. `_generate_aep_scenario_results` + merge interaction scenarios
8. Weighted score and persist

---

## 3. Operations and Execution Process

### Shared orchestration

| Phase | Behavior |
|-------|----------|
| **Launcher detection** | `launcher_detection_service` can pre-detect Adobe vs GTM on entry URL |
| **Concurrency** | `MAX_CONCURRENT_AUDITS` parallel URL tasks with semaphore |
| **Cancellation** | `is_audit_cancelled(audit_session_id)` between phases |
| **Live results** | Each URL's scenarios written before batch completes |
| **WebSocket** | Per-scenario updates and progress percentage |
| **Fallback** | Single-URL legacy path may fall back to mock data on engine exception |

### Detection: Adobe Launch (`_detect_adobe_analytics`)

| Signal | Detection method |
|--------|------------------|
| **Analytics beacons** | Network requests containing `/b/ss/` |
| **RSID** | Regex on beacon path: `/b/ss/([^/]+)/` |
| **PageName** | Query `pageName=`, `gn=`, or POST body |
| **Launch container** | `launch-[id].min.js` in network; `window._satellite` in page |
| **Legacy DTM** | `satelliteLib-*.js` |
| **AppMeasurement JS** | `window.s`, AppMeasurement globals |
| **Web SDK (on Launch audit)** | `edge.adobedc.net`, `/interact`, `/ee` also captured for hybrid sites |
| **Challenge pages** | CAPTCHA / interstitial heuristics → WARN instead of FAIL where appropriate |

### Detection: AEP Web SDK (`_detect_aep_websdk`)

| Signal | Detection method |
|--------|------------------|
| **Alloy object** | Poll `window.alloy` up to 12s |
| **Launch on page** | `launch-*.js`, `_satellite` (often loads alloy) |
| **Edge calls** | `/interact`, `/ee` request capture |
| **Config / datastream ID** | URL query or POST body `datastreamId` / `configId` |
| **XDM events** | Parse POST JSON; classify web.webInteraction, search, form, commerce |
| **Page view** | XDM `web.webPageDetails` / event type `web.webpagedetails.pageViews` |
| **Tag firing** | Duplicate events, multiple datastreams, excessive firing analysis |
| **Stability** | Failed network requests, console errors, SDK init |

### Interaction engines (both modes)

| Engine | File | What it simulates |
|--------|------|-------------------|
| CTA | `cta_tracking_engine.py` | Visible buttons/links; expects tracking beacons/XDM |
| Form | `form_tracking_engine.py` | **Dynamic** per-form, per-phase simulation; classifies `formStart`, `formSubmit`, `fieldError` in beacons/XDM |
| Scroll | `scroll_depth_analyzer.py` | Milestones 25/50/75/100% |
| 404 | `page404_tracking_engine.py` | Synthetic 404 navigation on base URL |

---

## 4. Configuration and Setup Details

| Setting | Location | Effect |
|---------|----------|--------|
| Audit type | Audit page dialog | Routes engine (`launch` vs `aep_websdk`) |
| Audit depth | Quick / Standard / Deep | URL crawl breadth |
| Session storage | `audit_type_by_session_id` | Preserves type on results navigation |
| Johari filter | Audit Results | Filters FAIL/WARN/PASS visibility |
| Project + URL | Audit start payload | Scope of crawl |

**No Adobe credentials required** for diagnostics.

### Audit type mapping

| Frontend | Backend `audit_type` |
|----------|---------------------|
| `adobe_launch` | `launch` |
| `aep_websdk` | `aep_websdk` |
| `gtm` | `gtm` (separate doc) |

---

## 5. Backend Processing and Data Handling

### Scenario record shape

```json
{
  "scenario_id": "adobe_launch",
  "scenario_title": "Adobe Launch Container",
  "status": "FAIL",
  "evidence": ["https://assets.adobedtm.com/.../launch-xxx.min.js"],
  "details": "No Adobe Launch container found",
  "recommendation": "Implement Adobe Launch container",
  "source_url": "https://example.com/",
  "url_index": 1
}
```

### PRD category mapping (`_map_scenario_to_prd_category`)

Scenarios are grouped for weighted scoring:

| PRD category | Weight | Example scenario IDs |
|--------------|--------|----------------------|
| Tag Presence Audit | 1.5× | `adobe_analytics_beacons`, `adobe_analytics_js`, `adobe_launch` |
| Library Validation | 1.4× | `rsid_detection`, `pagename_detection`, `aep_config_id` |
| Interaction Tracking Audit | 1.2× | `button_click_tracking`, `aep_click_tracking_classified` |
| Form & Engagement Tracking Audit | 1.2× | `form_tracking_*`, `scroll_depth_tracking`, `aep_form_start_tracking` |
| Error Detection | 1.3× | `page404_error_tagging` |
| Tag Firing Behavior | 1.3× | `multiple_server_calls`, `multiple_report_suite`, `aep_duplicate_events` |
| Tracking Stability Audit | 1.1× | Reserved / sparse |

### Score formula

`health_score = Σ(category_score × weight) / Σ(weight) × 100`

| Status | Points |
|--------|--------|
| PASS | 1.0 |
| WARN | 0.5 |
| FAIL / ORPHAN | 0.0 |
| INFO | 0.0 (neutral) |

### Key scenario IDs — Adobe Launch

| scenario_id | Checks |
|-------------|--------|
| `adobe_analytics_beacons` | `/b/ss/` hits on page load |
| `adobe_analytics_js` | `s` / AppMeasurement present |
| `adobe_launch` | Launch script + `_satellite` |
| `adobe_dtm` | Legacy DTM (FAIL if present) |
| `multiple_server_calls` | Duplicate / excessive beacons |
| `rsid_detection` | Report suite in beacon |
| `multiple_report_suite` | More than one RSID on same page |
| `pagename_detection` | pageName in beacons |
| `button_click_tracking` | Aggregate CTA scenario |
| `scroll_depth_tracking` | AA scroll events / pev2 |
| `form_tracking_{n}_formStart` | Form *n* — start/focus beacon missing or present |
| `form_tracking_{n}_formSubmit` | Form *n* — submit beacon (when phase enabled) |
| `form_tracking_{n}_fieldError` | Form *n* — validation/error beacon (when phase enabled) |
| `form_tracking_analysis` | Summary when form engine could not run (WARN) |
| `page404_error_tagging` | 404 page beacon |

### Key scenario IDs — AEP Web SDK

| scenario_id | Checks |
|-------------|--------|
| `aep_alloy_launch` | Alloy + Launch presence |
| `aep_interact_ee` | Edge network calls |
| `aep_config_id` | Datastream / config ID |
| `aep_page_view` | Valid page view XDM |
| `aep_click_tracking_classified` | CTA / web.webInteraction |
| `aep_internal_search_classified` | Search events |
| `aep_form_start_tracking` | Dynamic — aggregates per-form formStart attempts vs AEP `/ee` hits |
| `aep_form_submit_classified` | Form submit events in XDM |
| `aep_scroll_depth` | Scroll milestones via Web SDK |
| `aep_duplicate_events` | Duplicate XDM sends |
| `aep_multiple_datastreams` | Multiple config IDs |
| `aep_excessive_firing` | High event volume |
| `page404_error_tagging` | 404 XDM/beacon |

---

## 5.1 Dynamic form scenario model (all form types)

The form engine does **not** emit one static `form_tracking_start` row. It discovers **visible forms** on each URL and emits **one scenario per form per tested phase**.

### Scenario ID format

```
form_tracking_{formIndex}_{phase}
```

| Field | Source | Example |
|-------|--------|---------|
| `formIndex` | 1-based order of visible `<form>` on page | `1`, `2`, `3` |
| `phase` | Interaction simulated + beacon class expected | `formStart`, `formSubmit`, `fieldError` |

### Event classification (`form_tracking_engine.py`)

| Phase | Classified when beacon/XDM contains |
|-------|-------------------------------------|
| **formStart** | `formStart`, `form_start`, `formbegin`, `pe=lnk_o`, form start in Launch |
| **formSubmit** | `formSubmit`, `form_submit`, `formcomplete`, submit in events |
| **fieldError** | `fieldError`, `validationerror`, `formvalidation` |

### Dynamic row fields (used by Auto-Heal)

| Field | Dynamic content |
|-------|-----------------|
| `scenario_id` | `form_tracking_2_formStart` |
| `scenario_title` | `Form 2 - Form Start` |
| `details` | `Form 2 did not trigger formStart tracking event` |
| `evidence` | Beacon URL snippets when PASS; empty or exception text when FAIL |
| `recommendation` | Context-specific (working vs add tracking vs fix execution error) |
| `source_url` | Page where form was found |

### Multiple forms example

Page with contact form (index 1) and newsletter form (index 2):

| scenario_id | status | Meaning |
|-------------|--------|---------|
| `form_tracking_1_formStart` | FAIL | Contact form start not tracked |
| `form_tracking_2_formStart` | PASS | Newsletter form start tracked |

Auto-Heal on row 1 must deploy **only** start tracking for form 1 — not form 2.

### AEP form dynamics

`aep_form_start_tracking` aggregates counts from per-form simulation (`forms_found`, AEP hits per `formStart`). Details list how many forms were detected vs how many produced valid AEP events — response text changes per audit run.

---

## 6. APIs, Services, and Integrations

| Component | Role |
|-----------|------|
| Audit start API | Via `ComprehensiveAuditService` / base routes |
| WebSocket | `websocket_manager.send_scenario_update`, status updates |
| Playwright | Headless Chromium with audit-tuned args |
| `real_time_audit_monitor` | Progress metadata |
| `audit_excel_export` | Export with `audit_type` filter |
| `audit_logger` | Session logs in DB |

**No Adobe IMS / Reactor API** during diagnostics.

---

## 7. Error Handling and Recovery

| Mechanism | Behavior |
|-----------|----------|
| **Challenge retry** | Adobe Launch detection retries once on interstitial |
| **CTA timeout** | 300s cap; audit continues without CTA scenarios |
| **Form analysis missing** | WARN row `form_tracking_analysis` (not confirmed FAIL) |
| **404 timeout** | FAIL row still appended for export visibility |
| **Per-URL isolation** | Fresh DB session per parallel task |
| **Cancellation** | Clean browser teardown; cancelled result shape |
| **Late signal reconcile** | Launch/beacon evidence updated after CTA/form/scroll |

---

## 8. Real-Time Usage Examples

### Example A — Missing Launch container

1. User runs **Adobe Launch** audit on `https://bank.example.com`
2. No `launch-*.min.js`, no `_satellite`, no `/b/ss/` beacons
3. Results: `adobe_launch` **FAIL**, `adobe_analytics_beacons` **FAIL**, health score critical
4. Category **Tag Presence Audit** drives score down (1.5× weight)

### Example B — Form start not tracked (Launch, dynamic)

1. Page has two visible forms (contact = index 1, search = index 2)
2. Form engine simulates start on each; contact form has no `formStart` in `/b/ss/`
3. Dynamic rows: `form_tracking_1_formStart` **FAIL**, `form_tracking_2_formStart` **PASS**
4. User selects **only** the FAIL row → Auto-Heal plan scoped to form 1 + formStart phase

### Example C — AEP Web SDK missing page view

1. User runs **AEP Web SDK** audit
2. `alloy` present, `/ee` calls seen, but no page view XDM
3. `aep_page_view` **FAIL**; `aep_config_id` may **PASS**
4. Recommendation points to Launch rule or alloy `sendEvent` configuration

### Example D — Live streaming

1. Multi-URL audit with 10 pages
2. URL 3 completes → scenarios appear in Results while URL 4–10 still run
3. WebSocket emits per-scenario updates for loading UI

---

## 9. Logs, Monitoring, and Debugging

| Where | What to inspect |
|-------|-----------------|
| Audit session logs | Per-URL start/complete, health score |
| `technical_details` on audit row | `cta_tracking_analysis`, `form_tracking_analysis`, `scroll_depth_analysis` |
| Scenario `evidence` arrays | Raw beacon URLs, RSIDs, script URLs |
| `challenge_detected` flags | Explains WARN vs FAIL on presence checks |
| Browser HAR (manual) | Compare `/b/ss/` vs engine `ss_calls` |
| AEP: `ee_event_records` in detection | XDM classification debug |

**Debug checklist:**

1. Confirm `audit_type` in stored `technical_details` matches UI selection
2. For Launch: verify `/b/ss/` not blocked by consent/ad blocker in automation
3. For AEP: wait for alloy poll window (12s) before concluding missing SDK
4. Check if URL is base URL when expecting 404 scenario

---

## 10. Dependencies, Limitations, and Edge Cases

### Dependencies

- Playwright + Chromium
- Network access to target URLs
- Cookie/consent handling (`_apply_tracking_consent_cookies`)

### Limitations

- Cannot audit inside authenticated areas without session setup
- Hybrid sites (Launch + GTM + alloy) may produce cross-platform signals; Launch audit does not emit GA4 scenario rows
- CTA analysis may navigate away from page — late reconcile mitigates false negatives for Launch presence
- `_process_single_url` legacy path ignores `audit_type` and always uses Adobe engine (batch path is correct)

### Edge cases

- Multiple RSIDs → `multiple_report_suite` **FAIL**
- DTM detected → `adobe_dtm` **FAIL** (deprecated)
- Challenge page → presence scenarios **WARN** with retry guidance
- No forms on page → form scenarios omitted (not FAIL)
- Scroll on Launch: checks AA `pev2` scroll vs generic scroll events

---

## Next step in the outcome loop

Diagnostics is **Phase 1 (Detect)** of Adobe Auto-Heal. FAIL/WARN rows from this module are the input to:

- **Launch priority:** What works today, gaps, and P0–P3 build order — [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md)  
- **Phase 2–3:** Plan and deploy Adobe fixes — [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) §4–5  
- **Phase 4–5:** Verify fixes and health score improvement — [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) §6–7  

See [Adobe-Features-Overview.md](./Adobe-Features-Overview.md) for the full five-phase outcome loop.

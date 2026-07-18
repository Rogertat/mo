# Quick Analytics Scan — Architecture Reference

> **Document status:** Authoritative reference for the **Quick Analytics Scan** feature — purpose, API, workflow, detection logic, and planned modular layout.  
> **Parent document:** [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) (full Diagnose workflow; Quick Scan is the first lightweight probe in project onboarding).  
> **Related:** [Quick-Scan-Technical-Improvement-Plan.md](./Quick-Scan-Technical-Improvement-Plan.md) (regression-safe improvement plan), [Quick-Scan-Performance-Plan.md](./Quick-Scan-Performance-Plan.md) (timing analysis and optimization roadmap).  
> **Audience:** Engineers implementing or extending quick tag-presence detection.  
> **Code review baseline:** 2026-06-22 (current monolithic implementation in `services/quick_analytics_scan_service.py`).

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Overview](#1-overview) |
| 2 | [Role in the product flow](#2-role-in-the-product-flow) |
| 3 | [Planned module layout](#3-planned-module-layout) |
| 4 | [API contract](#4-api-contract) |
| 5 | [Execution model](#5-execution-model) |
| 6 | [Scan workflow (phases)](#6-scan-workflow-phases) |
| 7 | [Detection logic](#7-detection-logic) |
| 8 | [Progress & session storage](#8-progress--session-storage) |
| 8.1 | [Duration column (`scan_duration_seconds`)](#81-duration-column-scan_duration_seconds) |
| 9 | [Error handling](#9-error-handling) |
| 10 | [Relationship to full audit](#10-relationship-to-full-audit) |
| A | [Appendix: current file map](#appendix-current-file-map) |
| B | [Appendix: result schema](#appendix-result-schema) |

---

## 1. Overview

The **Quick Analytics Scan** is a lightweight, single-page Playwright probe that answers:

> *What analytics and tag-management tools appear to be present on this URL?*

It is **not** a full Diagnose audit. It does not run scenario scoring, interaction engines (CTA, form, scroll), 404 analysis, or auto-heal. It exists to give fast feedback during project creation / Smart Scan so the UI can pre-fill `project_detected_tools`, `tag_management_type`, and related onboarding fields.

### Design goals

| Goal | Constraint |
|------|------------|
| **Fast** | Target **10–15s** typical runtime after optimization (baseline ~30s) |
| **Lightweight** | Single URL, single browser context, no crawl |
| **Non-blocking API** | Return `scan_session_id` immediately; poll for status |
| **Broad detection** | Adobe AA, Launch, DTM, AEP Web SDK, Tealium, GTM, GA4 |
| **Windows-safe** | Playwright runs in a dedicated thread with Proactor event loop |

### Out of scope

- Multi-page crawling
- Weighted health scores / scenario pass-fail
- Data layer goal validation (Define Goals metrics)
- Auto-heal / Launch deploy
- WebSocket live updates (polling only)

---

## 2. Role in the product flow

```mermaid
sequenceDiagram
    participant UI as Frontend (Smart Scan / page.tsx)
    participant API as POST /api/quick-analytics-scan
    participant BG as Background thread
    participant PW as Playwright Chromium
    participant DB as quick_scan_sessions

    UI->>API: { project_id, url }
    API->>DB: create_scan_session (RUNNING)
    API-->>UI: { scan_session_id, status: RUNNING }
    API->>BG: run_in_executor(run_quick_scan_in_thread)
    loop Poll every ~1–2s
        UI->>API: GET .../status
        API->>DB: read progress
        API-->>UI: progress_percentage, current_phase
    end
    BG->>PW: navigate + detect
    PW-->>BG: network + JS signals
    BG->>DB: complete_scan(results_json)
    UI->>API: GET .../status (COMPLETED)
    UI-->>UI: populate detected tools / continue onboarding
```

**Trigger points (frontend):**

| Location | File |
|----------|------|
| Home / project flow | `frontend/app/page.tsx` |
| Smart Scan step | `frontend/components/smart-scan-step.tsx` |
| API client | `frontend/lib/audit-api.ts` → `AuditApiService.quickAnalyticsScan()` |

---

## 3. Planned module layout

Quick Scan will be extracted from the monolithic `quick_analytics_scan_service.py` into a dedicated package under `backend/services/quick_scan/`, with API routes in `backend/routers/quick_scan_routes.py`.

### Target directory structure

```
backend/
├── routers/
│   └── quick_scan_routes.py          # HTTP endpoints (extracted from base_routes.py)
└── services/
    └── quick_scan/
        ├── __init__.py               # Public exports
        ├── config.py                 # Timeouts, blocked resource types, env overrides
        ├── detection.py              # Network patterns, RSID extraction, result compilation
        ├── browser.py                # Playwright launch, resource blocking, cleanup
        ├── cookies.py                # Cookie-consent handling (capped selectors)
        ├── url_utils.py              # URL normalization, duration formatting
        ├── scanner.py                # QuickAnalyticsScanService orchestration
        ├── runner.py                 # run_quick_scan_in_thread (Windows event loop)
        └── status_manager.py         # DB-backed session progress (moved from quick_scan_status_manager.py)
```

### Module responsibilities

| Module | Responsibility |
|--------|----------------|
| `config.py` | Central tunables (`POST_LOAD_SIGNAL_TIMEOUT_S`, `BLOCKED_RESOURCE_TYPES`, etc.) |
| `detection.py` | `AnalyticsDetectionState` — request handler, DOM script fallback, JS evaluate, flags |
| `browser.py` | Chromium launch (proxy optional), route blocking for image/font/media |
| `cookies.py` | Accept/consent click with limited selector attempts |
| `scanner.py` | Phase orchestration: init → detect → analyze → finalize |
| `runner.py` | Thread entrypoint; sets `WindowsProactorEventLoopPolicy` on Windows |
| `status_manager.py` | CRUD on `quick_scan_sessions` table |
| `quick_scan_routes.py` | REST API; activity logging; background executor wiring |

### Backward compatibility

Thin re-export shims will remain at legacy paths until all imports are migrated:

| Legacy path | Re-exports from |
|-------------|-----------------|
| `services/quick_analytics_scan_service.py` | `services.quick_scan.runner`, `services.quick_scan.scanner` |
| `services/quick_scan_status_manager.py` | `services.quick_scan.status_manager` |

---

## 4. API contract

All routes are prefixed with `/api` (included via FastAPI router).

### `POST /api/quick-analytics-scan`

**Request** (`QuickAnalyticsScanRequest`):

```json
{
  "project_id": 374,
  "url": "xerabank.xerago.com"
}
```

**Response** (`QuickAnalyticsScanStartResponse`):

```json
{
  "scan_session_id": "scan_<uuid>",
  "status": "RUNNING",
  "message": "Scan started successfully"
}
```

### `GET /api/quick-analytics-scan/{scan_session_id}/status`

Returns progress. When `status === "COMPLETED"`, includes `results` inline.

| Field | Description |
|-------|-------------|
| `progress_percentage` | 0–100 |
| `current_phase` | `initializing` \| `loading` \| `analyzing` \| `finalizing` \| `completed` |
| `current_activity` | Human-readable step label |

If session not found (e.g. server restart), returns soft `RUNNING` at 0% rather than 404 — avoids breaking frontend poll loops.

### `GET /api/quick-analytics-scan/{scan_session_id}/results`

Returns final `QuickAnalyticsScanResponse` only when `status === "COMPLETED"`.

---

## 5. Execution model

### Why a background thread?

Playwright on Windows requires `asyncio.WindowsProactorEventLoopPolicy` for `create_subprocess_exec`. The main FastAPI event loop may use a selector loop that does not support subprocess creation. The scan therefore runs via:

```python
loop.run_in_executor(None, run_quick_scan_in_thread)
```

Inside the thread:

1. Create a new event loop (Proactor on Windows ≥ 3.8).
2. `loop.run_until_complete(scanner.scan(url, scan_session_id))`.
3. Shut down async generators and close the loop.

### Browser lifecycle

Each scan currently launches a **fresh** Chromium instance:

```
async_playwright().start() → chromium.launch() → new_context() → new_page() → ... → cleanup()
```

A shared browser pool is a future optimization (see performance plan).

### Optional web proxy

If Web Proxy settings are enabled, `choose_random_proxy_from_settings()` supplies a Playwright `proxy` dict at launch time.

---

## 6. Scan workflow (phases)

### Phase 1 — Initialize (0–15%)

| Step | Activity |
|------|----------|
| Normalize URL | Add `https://` if missing; strip stray slashes |
| Start Playwright | Launch headless Chromium, optional proxy |
| New context | 1920×1080 viewport, custom user-agent, ignore HTTPS errors |
| New page | Attach network `request` listener |

### Phase 2 — Detect (15–70%)

| Step | Activity |
|------|----------|
| Navigate | `page.goto(url, wait_until="domcontentloaded")` |
| Settle | Wait for analytics signals (network / JS) — **planned: event-driven** |
| Cookie consent | Click common Accept/Agree selectors if visible |
| DOM fallback | Scan `<script src>` for Launch / DTM patterns |
| Early exit check | Skip long JS wait if beacons or Launch already seen |
| Interaction simulation | Light scroll + mouse move to trigger delayed tags |
| Final signal wait | Short wait for late beacons — **planned: event-driven** |
| Second pass | Re-scan captured `all_requests` for missed patterns |

### Phase 3 — Analyze (70–90%)

| Step | Activity |
|------|----------|
| JS evaluate | `window.s`, `_satellite`, `AppMeasurement`, `alloy`, `utag`, `dataLayer`, `gtag` |
| Compile flags | `adobe_beacons_detected`, `launch_container_detected`, `websdk_detected`, etc. |
| Log summary | AEP Web SDK composite result line |

### Finalize (90–100%)

| Step | Activity |
|------|----------|
| Duration | `scan_duration_seconds`, formatted string, ISO timestamps |
| Cleanup | Close page, context, browser, stop Playwright |
| Persist | `scan_status_manager.complete_scan()` |

### Progress mapping (current)

| % | Phase label |
|---|-------------|
| 5 | Initializing browser |
| 10–15 | Browser ready |
| 20–30 | Loading page |
| 40–50 | Network / cookies |
| 60–69 | Script detection / interactions |
| 70 | Phase 2 complete |
| 72–78 | JavaScript analysis |
| 90 | Finalizing |
| 100 | Completed |

---

## 7. Detection logic

Detection uses **two channels**: live network interception and DOM/JS inspection.

### 7.1 Network request handler

Registered on `page.on("request")`. Every request is appended to `all_requests`; patterns are matched inline.

| Signal | Rule |
|--------|------|
| **Adobe Analytics beacon** | URL contains `/b/ss/` |
| **RSID extraction** | Regex `/b/ss/([^/]+)/` — supports comma-separated suites |
| **Adobe Launch** | Regex `launch-[a-zA-Z0-9]+\.min\.js` |
| **Adobe DTM** | Regex `satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js` |
| **AEP Web SDK** | Strict Adobe Edge `/ee/.../vN/(interact\|collect)` URL |
| **Tealium** | `tags.tiqcdn.com` or `utag.js` / `utag.sync.js` |
| **Google Tag Manager** | `/gtm.js` loader request |
| **Google tag / GA4 / Ads** | `/gtag/js` with any `id` value (`G-*`, `AW-*`, `DC-*`, etc.) |

### 7.2 DOM script fallback

After navigation, `document.querySelectorAll('script[src]')` is evaluated. It catches Launch, DTM, GTM, and gtag loader scripts when headless mode misses network events.

### 7.3 JavaScript globals

```javascript
{
  hasS: typeof window.s !== 'undefined',
  hasSatellite: typeof window._satellite !== 'undefined',
  hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
  hasAlloy: typeof window.alloy !== 'undefined',
  hasUtag: typeof window.utag !== 'undefined',
  hasDataLayer: typeof window.dataLayer !== 'undefined',
  hasGoogleTagManager: typeof window.google_tag_manager !== 'undefined',
  hasGtag: typeof window.gtag !== 'undefined'
}
```

### 7.4 Composite result flags

| Output field | Logic |
|--------------|-------|
| `adobe_beacons_detected` | `len(beacon_urls) > 0` |
| `launch_container_detected` | Launch script in network/DOM **or** `hasSatellite` |
| `websdk_detected` | `hasAlloy/hasAlloyNS` **or** (`Launch` and a strict Edge request) |
| `tealium_detected` | Tealium network **or** `hasUtag` |
| `gtm_detected` | GTM network/global **or** Google-tag/GA evidence. `hasDataLayer` alone is NOT proof. |
| `ga_detected` | Any gtag loader request **or** `hasGtag`; maps to the single `gtm` audit category |

Consent handling polls briefly for late-rendered banners. When Quick Scan accepts
consent, it performs a bounded post-consent probe for `google_tag_manager` or
`gtag`, because consent-gated Google libraries can attach several seconds later.

### 7.5 Early-exit optimization (partial)

If beacons, Launch scripts, DTM scripts, or key JS globals are already present, the 5s `wait_for_function` timeout is skipped. Further optimizations are documented in the performance plan.

---

## 8. Progress & session storage

### Table: `quick_scan_sessions`

Managed by `QuickScanStatusManager` (singleton).

| Column | Purpose |
|--------|---------|
| `scan_session_id` | `scan_<uuid>` primary lookup key |
| `project_id` | Owning project |
| `url` | Scanned URL |
| `status` | `RUNNING` \| `COMPLETED` \| `FAILED` |
| `progress_percentage` | 0–100 |
| `current_phase` / `current_activity` | UI progress text |
| `error` | Top-level failure message (when applicable) |
| `results_json` | Full scan result dict on completion |
| **`scan_duration_seconds`** | **Queryable total scan time (seconds)** — denormalized from scanner; see [§8.1](#81-duration-column-scan_duration_seconds) |
| `start_time` | Session created (UTC naive) |
| `completed_time` | Session finished (UTC naive) |
| `last_update` | Last progress or complete update; used by `cleanup_old_sessions()` |
| `created_at` / `updated_at` | DB audit columns (if present); not written by application code today |

`cleanup_old_sessions(max_age_hours=24)` removes stale rows by `last_update` (method exists; **not yet wired** to a scheduler).

### 8.1 Duration column (`scan_duration_seconds`)

**Planned column** on `quick_scan_sessions` for reporting and performance tracking without parsing `results_json`.

| Aspect | Detail |
|--------|--------|
| **Type** | `DOUBLE NULL` (MySQL) / `REAL NULL` (SQLite) |
| **Source** | Copied from `results.scan_duration_seconds` when `complete_scan()` or `fail_scan()` runs |
| **Meaning** | Playwright scan wall time (`scanner.scan()` start → end), same as API `scan_duration_seconds` |
| **Not the same as** | `completed_time - start_time` (includes thread scheduling and DB overhead) |

**Population:**

```text
create_scan_session()     → scan_duration_seconds = NULL
update_progress()         → unchanged
complete_scan(results)    → scan_duration_seconds = results["scan_duration_seconds"]
fail_scan() + error path  → scan_duration_seconds from partial results when available
```

**Migration:** `backend/migrations/add_quick_scan_duration_column.py` — `ALTER TABLE` + optional backfill from `results_json`.

**Example queries:**

```sql
-- Average duration (completed scans)
SELECT AVG(scan_duration_seconds)
FROM quick_scan_sessions
WHERE status = 'COMPLETED' AND scan_duration_seconds IS NOT NULL;

-- Slow scans (> 20s)
SELECT scan_session_id, project_id, url, scan_duration_seconds, completed_time
FROM quick_scan_sessions
WHERE scan_duration_seconds > 20
ORDER BY completed_time DESC;
```

**API exposure (planned):** Optional field on `GET .../status` when `COMPLETED`; already on `GET .../results` via `results_json`.

#### Timestamp columns — current usage

| Column | Written | Returned by status API | Used by app today |
|--------|---------|------------------------|-------------------|
| `start_time` | Yes | No | Stored only |
| `completed_time` | Yes | No | Stored only |
| `last_update` | Yes | No | Intended for retention cleanup (cleanup not scheduled) |
| `created_at` / `updated_at` | DB defaults | No | Not referenced in Quick Scan code |

Duration for product/ops use should prefer **`scan_duration_seconds`** (column or `results_json`) over session timestamp deltas.

---

## 9. Error handling

| Error type | Behavior |
|------------|----------|
| **DNS / name not resolved** | `ValueError` with user-friendly domain message; `success: false` |
| **Timeout** (`wait_for_function`, network idle) | Logged at debug; scan continues with partial results |
| **Playwright not installed** | Actionable error: run `playwright install chromium` |
| **Other exceptions** | `fail_scan()` if not timeout/DNS; returns default empty result shape |

Failed scans still record `scan_duration_seconds` and timestamps.

---

## 10. Relationship to full audit

| Aspect | Quick Scan | Full Diagnose Audit |
|--------|------------|---------------------|
| Engine | `QuickAnalyticsScanService` | `AdvancedAnalyticsAuditEngine` via `ComprehensiveAuditService` |
| Duration | ~10–30s | ~60–180s+ per page |
| Interaction scope | None (presence only) | User-selected (`page_load`, `cta`, `form`, …) |
| Scenarios | None | 9+ weighted scenarios |
| 404 analysis | No | Yes (base URL) |
| Auto-heal | No | Optional post-audit |
| Browser | New instance per scan | Shared browser across URL batch |

Quick Scan answers **what tools exist**; full audit answers **whether they work correctly** against configured goals.

---

## Appendix: current file map

| File | Status | Notes |
|------|--------|-------|
| `backend/services/quick_analytics_scan_service.py` | **Current** | Monolithic scanner (~820 lines) |
| `backend/services/quick_scan_status_manager.py` | **Current** | DB session manager |
| `backend/routers/base_routes.py` | **Current** | Quick scan endpoints (lines ~4240–4444) |
| `backend/schemas.py` | **Current** | `QuickAnalyticsScan*` Pydantic models |
| `backend/tests/test_services_comprehensive.py` | **Current** | `TestQuickAnalyticsScanService` (stale API references) |

### Planned file map (post-refactor)

| File | Role |
|------|------|
| `backend/services/quick_scan/*.py` | Modular implementation |
| `backend/routers/quick_scan_routes.py` | Dedicated router |
| `backend/main.py` | `app.include_router(quick_scan_routes.router)` |

---

## Appendix: result schema

Key fields returned in `results_json` / `QuickAnalyticsScanResponse`:

```json
{
  "success": true,
  "url": "https://xerabank.xerago.com",
  "adobe_beacons_detected": false,
  "launch_container_detected": true,
  "rsids_found": [],
  "beacon_count": 0,
  "websdk_detected": false,
  "websdk_edge_requests": [],
  "tealium_detected": false,
  "tealium_requests": [],
  "gtm_detected": true,
  "ga_detected": true,
  "js_objects": {
    "hasS": false,
    "hasSatellite": true,
    "hasAppMeasurement": true,
    "hasAlloy": false,
    "hasUtag": false,
    "hasDataLayer": true,
    "hasGoogleTagManager": true,
    "hasGtag": false
  },
  "scan_duration_seconds": 30.3,
  "scan_duration_formatted": "30.3s",
  "scan_start_time": "2026-06-22T18:06:07",
  "scan_end_time": "2026-06-22T18:06:38"
}
```

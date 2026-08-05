# Quick Analytics Scan — Technical Improvement Plan

> **Document status:** Engineering improvement plan with regression-safe constraints.  
> **Companion documents:**  
> - [Quick-Scan-Architecture.md](./Quick-Scan-Architecture.md) — architecture reference  
> - [Quick-Scan-Performance-Plan.md](./Quick-Scan-Performance-Plan.md) — timing deep-dive and config tunables  
> **Baseline:** `services/quick_analytics_scan_service.py` (~820 lines, monolithic)  
> **Measured baseline:** 30.3s on `xerabank.xerago.com` (`application_20260622_180413.log`, 2026-06-22)  
> **Constraint:** All changes must **maintain or improve** detection accuracy and coverage. No reduction in effectiveness.

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Executive summary](#1-executive-summary) |
| 2 | [Current workflow and architecture](#2-current-workflow-and-architecture) |
| 3 | [Detection coverage inventory](#3-detection-coverage-inventory) |
| 4 | [Identified bottlenecks and limitations](#4-identified-bottlenecks-and-limitations) |
| 4.1 | [Session timing & observability gaps](#41-session-timing--observability-gaps) |
| 5 | [Non-regression principles](#5-non-regression-principles) |
| 6 | [Proposed technical improvements](#6-proposed-technical-improvements) |
| 7 | [Phased delivery plan](#7-phased-delivery-plan) |
| 8 | [Validation and regression strategy](#8-validation-and-regression-strategy) |
| 9 | [Success criteria](#9-success-criteria) |
| 10 | [Risks and mitigations](#10-risks-and-mitigations) |

---

## 1. Executive summary

### Problem

Quick Scan is functionally correct but **slow for what it does**. A single-page presence check takes ~30s because most time is spent in **fixed sleeps and timeout waits**, not in detection work. The implementation is also **monolithic** — scanner, detection, browser, status, and API routes are scattered across large files, making safe performance tuning harder.

### Proposed direction

1. **Modularize** into `services/quick_scan/` + `routers/quick_scan_routes.py` without changing the external API contract.
2. **Replace fixed sleeps with event-driven waits** that terminate as soon as a presence signal is detected.
3. **Block non-essential resources** (images, fonts, media) to speed navigation without affecting script/beacon capture.
4. **Cap cookie-consent probing** while preserving consent-gated tag loading paths.
5. **Add regression tests and golden fixtures** before merging performance changes.

### Target outcomes

| Metric | Current | Phase 1 target | Constraint |
|--------|---------|----------------|------------|
| Typical scan duration | ~30s | **10–15s** | Same detection results on baseline sites |
| Detection signals | 7 platforms | **7 platforms** | No signal removed |
| API contract | 3 endpoints | **Unchanged** | Frontend poll flow intact |
| Windows compatibility | Thread + Proactor | **Preserved** | No subprocess errors |

---

## 2. Current workflow and architecture

### 2.1 System context

```mermaid
flowchart LR
    subgraph Frontend
        UI[page.tsx / smart-scan-step.tsx]
        API_CLIENT[audit-api.ts]
    end
    subgraph Backend
        ROUTES[base_routes.py endpoints]
        STATUS[quick_scan_status_manager.py]
        SERVICE[quick_analytics_scan_service.py]
        DB[(quick_scan_sessions)]
    end
    subgraph Runtime
        THREAD[run_in_executor thread]
        PW[Playwright Chromium]
        SITE[Target website]
    end

    UI --> API_CLIENT
    API_CLIENT --> ROUTES
    ROUTES --> STATUS
    ROUTES --> THREAD
    THREAD --> SERVICE
    SERVICE --> PW
    PW --> SITE
    STATUS --> DB
    SERVICE --> STATUS
```

Quick Scan sits at the **start of onboarding** (Smart Scan / project creation). It informs tool detection before the user configures goals or runs a full Diagnose audit.

### 2.2 API layer (current)

| Endpoint | Handler | Behavior |
|----------|---------|----------|
| `POST /api/quick-analytics-scan` | `base_routes.quick_analytics_scan` | Validates project, creates DB session, starts background thread |
| `GET .../status` | `base_routes.get_quick_scan_status` | Poll progress; soft-initializing if session missing |
| `GET .../results` | `base_routes.get_quick_scan_results` | Final results when `COMPLETED` |

**Schemas:** `QuickAnalyticsScanRequest`, `QuickAnalyticsScanStartResponse`, `QuickAnalyticsScanStatusResponse`, `QuickAnalyticsScanResponse` in `schemas.py`.

### 2.3 Execution model (current)

```
FastAPI request
  → scan_status_manager.create_scan_session()
  → loop.run_in_executor(None, run_quick_scan_in_thread)
       → Windows: WindowsProactorEventLoopPolicy + new_event_loop()
       → QuickAnalyticsScanService().scan(url, scan_session_id)
       → scan_status_manager.complete_scan() | fail_scan()
```

**Why a thread?** Playwright subprocess creation fails on Windows when the main asyncio loop uses a selector-based policy. The dedicated thread isolates this.

### 2.4 Scanner internal workflow (current)

```mermaid
flowchart TD
    START[scan] --> NORM[Normalize URL]
    NORM --> INIT[_initialize_browser]
    INIT --> DETECT[_detect_adobe_analytics]

    DETECT --> LISTEN[Attach page.on request handler]
    LISTEN --> GOTO[goto domcontentloaded 60s]
    GOTO --> IDLE[wait networkidle 5s]
    IDLE --> S1[sleep 2s]
    S1 --> COOK[_handle_cookies up to 18 selectors]
    COOK --> S2[sleep 3s]
    S2 --> DOM[DOM script src fallback]
    DOM --> EARLY{analytics_already_detected?}
    EARLY -->|No| WF[wait_for_function 5s]
    EARLY -->|Yes| SKIP1[skip]
    WF --> SCROLL[scroll + mouse]
    SKIP1 --> SCROLL
    SCROLL --> S3[sleep 1s + 1s + 5s]
    S3 --> PASS2[Second-pass all_requests review]
    PASS2 --> JS[_check_javascript_objects]
    JS --> COMPILE[Compile result flags]
    COMPILE --> CLEAN[_cleanup browser]
    CLEAN --> END[Return results + duration]
```

### 2.5 Component responsibilities (current)

| Component | File | Responsibility |
|-----------|------|----------------|
| HTTP + activity log | `routers/base_routes.py` (~200 lines) | Auth, project check, executor wiring |
| Scan orchestration | `quick_analytics_scan_service.py` | Phases, progress %, error taxonomy |
| Network + DOM detection | Same file (`_detect_adobe_analytics`) | Pattern matching, RSID extraction |
| JS globals check | Same file (`_check_javascript_objects`) | `window.s`, `_satellite`, etc. |
| Cookie consent | Same file (`_handle_cookies`) | Generic Accept/Agree selectors |
| Browser lifecycle | Same file (`_initialize_browser`, `_cleanup`) | Chromium launch, proxy, teardown |
| Session persistence | `quick_scan_status_manager.py` | MySQL `quick_scan_sessions` CRUD |
| Thread entry | Same file (`run_quick_scan_in_thread`) | Event loop policy for Windows |

### 2.6 Data flow

```
Network requests ──► handle_request() ──► beacon_urls, launch_scripts, websdk_edge_requests, ...
DOM <script src>  ──► page.evaluate()   ──► launch_scripts (fallback)
page.evaluate()   ──► js_check          ──► hasS, hasSatellite, hasAlloy, ...
all_requests      ──► second pass       ──► catch late/missed patterns
                         │
                         ▼
              Composite flags (adobe_beacons_detected, websdk_detected, ...)
                         │
                         ▼
              results_json in quick_scan_sessions
                         │
                         ▼
              scan_duration_seconds column (planned denormalized copy)
```

### 2.7 Architectural limitations (structural, not performance)

| Limitation | Impact |
|------------|--------|
| Monolithic service file | Hard to unit-test detection vs browser vs orchestration in isolation |
| Routes embedded in `base_routes.py` | 5000+ line router; Quick Scan changes risk unrelated regressions |
| No sub-phase timing | Cannot pinpoint which wait dominates per site |
| In-memory status comments outdated | Docstrings mention in-memory sessions; actual storage is MySQL |
| Stale unit tests | `test_services_comprehensive.py` references non-existent `start_scan` API |

---

## 3. Detection coverage inventory

**This inventory defines the regression contract.** Any improvement must preserve every row.

### 3.1 Platform signals

| Platform | Network detection | DOM fallback | JS globals | Output field |
|----------|-------------------|--------------|------------|--------------|
| Adobe Analytics beacons | `/b/ss/` | — | `window.s`, `AppMeasurement` | `adobe_beacons_detected`, `beacon_count`, `rsids_found` |
| Adobe Launch | `launch-*.min.js` | `assets.adobedtm.com` scripts | `window._satellite` | `launch_container_detected` |
| Adobe DTM (legacy) | `satelliteLib-*.js` | script `src` regex | — | `dtm_scripts` (in full results) |
| AEP Web SDK | `/interact`, `/ee`, `/ee/` | — | `window.alloy` | `websdk_detected`, `websdk_edge_requests` |
| Tealium | `tags.tiqcdn.com`, `utag.js` | — | `window.utag` | `tealium_detected`, `tealium_requests` |
| Google Tag Manager | `googletagmanager.com` + `gtm.js` | — | `dataLayer`, `google_tag_manager` | `gtm_detected`, `gtm_requests` |
| Google Analytics 4 | `/gtag/js?id=G-` | — | `window.gtag` | `ga_detected`, `ga_requests` |

### 3.2 Composite logic (must not change)

```text
websdk_detected = (launch_scripts OR hasSatellite OR hasAlloy) AND (interact/ee request exists)

launch_container_detected = launch_scripts OR hasSatellite

adobe_beacons_detected = len(beacon_urls) > 0   # separate from JS-based adobe presence
```

### 3.3 Behavioral safeguards (current, must preserve)

| Behavior | Purpose |
|----------|---------|
| Second-pass over `all_requests` | Catches beacons/Web SDK/GTM/GA missed in live handler |
| DOM script fallback | Headless may miss network events for cached Launch scripts |
| Early skip of `wait_for_function` | When network/DOM already shows analytics |
| Cookie consent handling | Unblocks consent-gated Launch on EU sites |
| Scroll + mouse simulation | Triggers delayed/interaction-gated beacons |
| DNS-friendly error messages | User-facing domain validation feedback |
| Graceful timeout handling | Partial results instead of hard fail on `wait_for_function` |
| Optional web proxy | Enterprise proxy settings via `choose_random_proxy_from_settings()` |

---

## 4. Identified bottlenecks and limitations

### 4.1 Performance bottlenecks

| ID | Bottleneck | Est. cost | Root cause | Safe to optimize? |
|----|------------|-----------|------------|-----------------|
| **B1** | Fixed sleep budget | **12s minimum** | `sleep(2+3+1+1+5)` always runs | Yes — replace with events |
| **B2** | `networkidle` wait | **0–5s** | GTM/analytics sites rarely idle; often times out | Yes — remove; use signal wait |
| **B3** | Cold browser launch | **3–5s** | New Playwright + Chromium per scan | Yes — pool (Phase 2) |
| **B4** | Full asset loading | **2–8s** | No resource blocking; all images/fonts load | Yes — block non-essential types |
| **B5** | Cookie selector loop | **0–18s** worst case | 18 selectors × 1000ms each | Yes — cap count/timeout |
| **B6** | `wait_for_function` | **0–5s** | Only when no early detection | Partially — keep when needed |
| **B7** | Sequential progress DB writes | **<1s** | `update_progress` per step | Low priority |

### 4.2 Accuracy / coverage limitations (not introduced by optimization — pre-existing)

| ID | Limitation | Description | Improvement plan address |
|----|------------|-------------|--------------------------|
| **L1** | Single page only | No multi-URL or SPA route coverage | Out of scope for Quick Scan; full audit handles this |
| **L2** | Strict Web SDK rule | Launch without `/interact`/`/ee` → `websdk_detected: false` | **Intentional** — do not relax |
| **L3** | No stealth evasions | Unlike full audit engine, quick scan uses basic headless | Optional: reuse `playwright_audit_browser` stealth (Phase 2) |
| **L4** | Beacon timing | Sites firing beacons only after long user journeys may be missed | Preserve scroll + final signal wait when no beacon yet |
| **L5** | Consent frameworks | Only generic selectors; no OneTrust/Cookiebot-specific IDs | Phase 2: pluggable consent strategies |
| **L6** | No RSID from JS | RSIDs only parsed from beacon URLs | Future enhancement; not a regression risk |
| **L7** | Session lost on restart | Poll returns soft-initializing; scan cannot resume | Phase 2: optional job queue |

### 4.3 Operational limitations

| ID | Limitation | Impact |
|----|------------|--------|
| **O1** | One browser per concurrent scan | Memory spikes under parallel onboarding |
| **O2** | No structured PERF logging | Hard to prove optimization wins in production |
| **O3** | No golden test fixtures | Performance refactors lack automated accuracy checks |

### 4.1 Session timing & observability gaps

Today, total scan time exists only inside `results_json` (`scan_duration_seconds`, `scan_duration_formatted`). Session-level timestamps are written but underused:

| Field | Today | Planned |
|-------|-------|---------|
| `results_json.scan_duration_seconds` | Set by scanner; returned via `GET .../results` | Unchanged (source of truth) |
| `quick_scan_sessions.scan_duration_seconds` | **Missing** | **New column** — copied on complete/fail for SQL/reporting |
| `start_time` / `completed_time` | Written; not in status API | Keep for wall-clock audit; optional `session_elapsed` reporting |
| `last_update` | Updated each progress tick | Wire `cleanup_old_sessions()` to scheduler |
| `created_at` / `updated_at` | DB-only | No app change required |

**Why a dedicated column?**

- Query p50/p95 duration without `JSON_EXTRACT`
- Index/filter slow scans in admin or ops dashboards
- Compare before/after performance optimizations (Phase 1)
- Align with `analytics_presence_audits.performance_metrics` pattern for full audits

**Non-regression:** Column is denormalized from existing scanner output — no second timer, no change to detection logic.

---

## 5. Non-regression principles

All proposed changes must satisfy these rules:

### 5.1 Detection parity

| Rule | Implementation |
|------|----------------|
| **Same patterns** | All regex and URL substring rules copied verbatim to `detection.py` |
| **Same composite flags** | `websdk_detected`, `launch_container_detected` logic unchanged |
| **Same second pass** | Final iteration over `all_requests` retained |
| **Same DOM fallback** | `document.querySelectorAll('script[src]')` scan retained |
| **Same JS evaluate** | Identical `window.*` checks |

### 5.2 Conditional shortening (not removal)

Waits may be **shortened only when safe**:

```text
IF presence_signal_detected THEN skip_remaining_idle_waits
ELSE run_minimum_required_wait(timeout_config)
```

| Step | Skip condition | Minimum when not skipped |
|------|----------------|--------------------------|
| Post-load wait | Beacon, Launch, DTM, GTM, or key JS global | `POST_LOAD_SIGNAL_TIMEOUT_S` (default 3s) |
| Cookie handling | `SKIP_COOKIES_IF_DETECTED` and Launch/beacon found | Full capped cookie flow |
| `wait_for_function` | `analytics_already_detected` | `JS_WAIT_TIMEOUT_MS` (default 3s) |
| Final beacon wait | Beacon found OR `SKIP_FINAL_WAIT_IF_DETECTED` disabled | `FINAL_SIGNAL_TIMEOUT_S` (default 2s) |

**Never skip** cookie handling when **no** analytics signal exists — consent may be the only path to Launch.

### 5.3 Resource blocking safety

| Allow | Block |
|-------|-------|
| `document`, `script`, `stylesheet`, `xhr`, `fetch`, `websocket`, `other` | `image`, `font`, `media` |

Stylesheets remain allowed so consent banner layout remains clickable.

### 5.4 API and schema freeze

- No changes to endpoint paths, request/response shapes, or poll semantics.
- `results_json` keys remain backward compatible; new keys (e.g. `timing_breakdown`) are additive only.

---

## 6. Proposed technical improvements

### 6.1 Module extraction (maintainability — no behavior change)

**Goal:** Isolate concerns without altering scan logic in the first commit.

```
backend/services/quick_scan/
├── __init__.py
├── config.py           # Tunables + env overrides
├── detection.py        # AnalyticsDetectionState, patterns, compile_results()
├── browser.py          # Launch, resource blocking, cleanup
├── cookies.py          # Capped consent handling
├── url_utils.py        # normalize_url, format_duration
├── scanner.py          # QuickAnalyticsScanService orchestration
├── runner.py           # run_quick_scan_in_thread
└── status_manager.py   # Moved from quick_scan_status_manager.py

backend/routers/quick_scan_routes.py   # Extracted from base_routes.py
```

**Legacy shims** at old import paths re-export public API until all callers migrate.

**Regression risk:** Low if first commit is refactor-only (no logic changes).

---

### 6.2 Event-driven waits (performance — regression-safe)

**Replace:**

```python
await self.page.wait_for_load_state("networkidle", timeout=5000)
await asyncio.sleep(2)
# ... later ...
await asyncio.sleep(3)
# ... later ...
await asyncio.sleep(5)
```

**With:**

```python
await state.wait_for_signal(POST_LOAD_SIGNAL_TIMEOUT_S)   # after goto
await handle_cookies(...)                                  # unchanged logic, capped
await state.wait_for_signal(POST_COOKIE_SIGNAL_TIMEOUT_S)
# ... conditional wait_for_function ...
await simulate_light_interactions(page)
await state.wait_for_signal(FINAL_SIGNAL_TIMEOUT_S)       # only if no beacon yet
```

`AnalyticsDetectionState` sets `asyncio.Event` on first matching network pattern — same conditions as current `handle_request`.

**Regression risk:** Low if minimum timeouts sum to ≥ current worst-case for sites with **no** early signals. Sites with early Launch (e.g. xerabank) become faster without losing detection.

---

### 6.3 Resource blocking (performance — regression-safe)

Install route handler before `goto`:

```python
await page.route("**/*", _block_non_essential)
```

Scripts and XHR continue loading → beacons, Launch, `/interact`, GTM unaffected.

**Regression risk:** Low — validated on image-heavy sites; stylesheets not blocked.

---

### 6.4 Cookie consent cap (performance — regression-safe)

| Current | Proposed |
|---------|----------|
| 18 selectors, 1000ms each | 5 selectors, 500ms each |
| Always runs | Skip when `SKIP_COOKIES_IF_DETECTED=true` and signal present |

Top selectors retained: `Accept`, `Agree`, `Allow all`, `[id*="accept"]`, `[class*="cookie"] button`.

**Regression risk:** Medium-low — mitigated by not skipping cookies when no analytics detected.

---

### 6.5 `scan_duration_seconds` column (observability — additive)

Add a queryable column on `quick_scan_sessions`:

| Item | Detail |
|------|--------|
| Column | `scan_duration_seconds DOUBLE NULL` |
| Migration | `migrations/add_quick_scan_duration_column.py` |
| Write path | `complete_scan()` and `fail_scan()` read `results.get("scan_duration_seconds")` |
| Backfill | `UPDATE ... SET scan_duration_seconds = JSON_EXTRACT(results_json, '$.scan_duration_seconds')` |
| API (optional) | Expose on `QuickAnalyticsScanStatusResponse` when `COMPLETED` |

**Regression risk:** None — read-only denormalization of existing result field.

### 6.6 Structured timing (observability — additive)

Add optional `timing_breakdown` to results:

```json
{
  "timing_breakdown": {
    "browser_init_ms": 3200,
    "navigation_ms": 2100,
    "signal_waits_ms": 1800,
    "cookies_ms": 400,
    "js_check_ms": 50,
    "cleanup_ms": 900
  }
}
```

**Regression risk:** None — additive field only.

---

### 6.7 Browser pool (Phase 2 — performance)

Singleton Chromium process; per-scan isolated `BrowserContext`.

| Benefit | Trade-off |
|---------|-----------|
| Save 3–5s per scan after first | Memory footprint; crash isolation |

**Regression risk:** Medium — requires pool health checks and context isolation tests.

---

### 6.8 Golden fixture tests (quality — enables safe iteration)

```text
tests/fixtures/quick_scan/
├── xerabank_launch_gtm.json      # expected flags from baseline log
├── websdk_interact_site.json
├── tealium_utag_site.json
└── no_analytics_site.json
```

Unit tests mock Playwright; integration tests (optional) hit recorded HAR replay.

**Regression risk:** None — increases confidence.

---

## 7. Phased delivery plan

### Phase 0 — Baseline & fixtures (prerequisite)

| Task | Deliverable | Regression guard |
|------|-------------|------------------|
| Capture baseline results for 4–5 URLs | JSON golden files | Defines expected flags |
| Add detection unit tests | `tests/test_quick_scan_detection.py` | Pattern parity tests |
| Document current timings | This plan + performance plan | Before/after comparison |
| Add `scan_duration_seconds` migration + backfill | DB column | Enables SQL baseline metrics |

### Phase 1 — Modularize + safe optimizations

| Task | Change type | Est. duration impact |
|------|-------------|------------------------|
| Add `quick_scan_sessions.scan_duration_seconds` column | Schema + `status_manager` | 0 (observability) |
| Persist duration in `complete_scan()` / `fail_scan()` | Data write | 0 |
| Extract `services/quick_scan/` package | Refactor | 0 |
| Extract `quick_scan_routes.py`, wire `main.py` | Refactor | 0 |
| Implement `AnalyticsDetectionState` + event waits | Performance | **−8 to −12s** |
| Resource blocking | Performance | **−2 to −5s** |
| Cap cookie selectors | Performance | **−0 to −13s** worst case |
| Legacy import shims | Compatibility | 0 |
| Remove duplicate routes from `base_routes.py` | Cleanup | 0 |

**Phase 1 target:** 10–15s typical; **zero detection regressions** on golden fixtures.

### Phase 2 — Infrastructure improvements

| Task | Benefit |
|------|---------|
| Browser pool | −3 to −5s per scan |
| Domain result cache (5–15 min TTL) | Avoid duplicate scans in onboarding |
| Wire `cleanup_old_sessions()` to audit scheduler | Retention by `last_update` |
| PERF sub-phase logging | Production observability |
| p50/p95 reports from `scan_duration_seconds` | Ops dashboards |
| Optional stealth from `playwright_audit_browser` | Reduce headless detection false negatives |

### Phase 3 — Coverage enhancements (additive only)

| Task | Benefit |
|------|---------|
| Pluggable consent providers (OneTrust, Cookiebot) | Better EU site coverage |
| RSID extraction from `window.s_account` / Launch data elements | Richer onboarding data |
| `timing_breakdown` in API response schema | UX transparency |

---

## 8. Validation and regression strategy

### 8.1 Pre-merge checklist

| Check | Method |
|-------|--------|
| Golden fixture parity | Assert all boolean flags + `rsids_found` match baseline |
| API contract | Existing frontend poll flow against local backend |
| Windows thread runner | Manual or CI on Windows agent |
| xerabank end-to-end | `launch_container_detected=true`, `gtm_detected=true`, `websdk_detected=false` |
| Consent-gated site | Launch appears only after accept — still detected |
| Web SDK site | `websdk_detected=true` when `/interact` fires |
| No-analytics site | `success=true`, all flags false, no false positives |
| DNS invalid domain | Friendly `ValueError` message preserved |
| Duration | p50 ≤ 15s on baseline URL |
| `scan_duration_seconds` column | Matches `results_json` value on complete/fail |
| Backfill | Historical rows populated where `results_json` has duration |

### 8.2 Comparison methodology

For each golden URL, run **3 scans** before and after:

```
median(duration_after) / median(duration_before) ≤ 0.5   # at least 2× faster
flags_after == flags_before                               # exact match
```

### 8.3 Rollback triggers

Rollback if any of:

- Golden fixture flag mismatch
- New false positive on no-analytics fixture
- Web SDK site returns `websdk_detected: false` when `/interact` present
- Frontend onboarding breaks on poll/status contract

### 8.4 Feature flags (recommended)

| Env var | Default | Purpose |
|---------|---------|---------|
| `QUICK_SCAN_EVENT_WAITS` | `true` | Toggle event-driven vs legacy sleeps |
| `QUICK_SCAN_BLOCK_RESOURCES` | `image,font,media` | Empty = disable blocking |
| `QUICK_SCAN_LEGACY_MODE` | `false` | Full legacy sleep path for A/B |

Allows instant rollback in production without redeploying code.

---

## 9. Success criteria

### Functional (must pass)

- [ ] All 7 platform detection paths produce identical results on golden fixtures
- [ ] `websdk_detected` composite rule unchanged
- [ ] RSID extraction from `/b/ss/` beacons unchanged
- [ ] Second-pass `all_requests` review retained
- [ ] DOM script fallback retained
- [ ] API endpoints and response schemas unchanged
- [ ] Windows `run_quick_scan_in_thread` works

### Performance (should pass)

- [ ] xerabank p50 duration ≤ 15s (Phase 1)
- [ ] Fixed sleep budget ≤ 4s equivalent (Phase 1)
- [ ] No increase in timeout-related `success: false` rate

### Engineering (should pass)

- [ ] Quick Scan isolated in `services/quick_scan/` + dedicated router
- [ ] Detection logic unit-testable without Playwright
- [ ] Sub-phase timing logged or returned
- [ ] `scan_duration_seconds` column populated on every completed/failed scan
- [ ] SQL `AVG(scan_duration_seconds)` matches median from `results_json` sample

---

## 10. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Missed delayed beacon after shorter final wait | Medium | Medium | Keep final signal wait when `beacon_count == 0`; retain scroll |
| Consent-gated Launch not loading | Medium | High | Never skip cookies when no signal detected |
| Resource blocking breaks obscure tag loaders | Low | Medium | Only block image/font/media; feature flag to disable |
| Browser pool context leak | Medium | Medium | Defer to Phase 2; strict context-per-scan isolation |
| Refactor introduces subtle pattern change | Medium | High | Phase 0 golden tests; refactor-only commit first |
| Parallel scans exhaust memory | Low | Medium | Document concurrency limit; pool max contexts |

---

## Appendix: before/after workflow comparison

### Current (time-oriented)

```
goto → idle(5s) → sleep(2s) → cookies → sleep(3s) → [wait_fn 5s] → scroll → sleep(7s) → done
       └──────────── ~12–22s of waiting ────────────┘
```

### Proposed (signal-oriented)

```
goto → signal_wait(3s) → cookies* → signal_wait(2s) → [wait_fn 3s if needed] → scroll → signal_wait(2s)** → done
       * skipped only if signal already present
       ** skipped if beacon already captured
       └──────── best case ~0s wait, worst case ~10s ────────┘
```

**Coverage preserved:** Every detection path still executes; only **idle time** shrinks when evidence arrives early.

---

## Related documents

- [Quick-Scan-Architecture.md](./Quick-Scan-Architecture.md)
- [Quick-Scan-Performance-Plan.md](./Quick-Scan-Performance-Plan.md)
- [diagnose-modular-architecture.md](./diagnose-modular-architecture.md)

# Quick Analytics Scan — Performance Plan

> **Document status:** Timing analysis and optimization roadmap for Quick Scan.  
> **Parent document:** [Quick-Scan-Architecture.md](./Quick-Scan-Architecture.md).  
> **Improvement plan:** [Quick-Scan-Technical-Improvement-Plan.md](./Quick-Scan-Technical-Improvement-Plan.md) (non-regression constraints, phased delivery, validation).  
> **Baseline measurement:** `xerabank.xerago.com` — **30.3s** (`application_20260622_180413.log`, 2026-06-22).  
> **Target:** **10–15s** typical runtime without reducing detection accuracy for tag presence.

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Baseline timing breakdown](#1-baseline-timing-breakdown) |
| 2 | [Root cause analysis](#2-root-cause-analysis) |
| 3 | [Optimization plan](#3-optimization-plan) |
| 4 | [Planned config tunables](#4-planned-config-tunables) |
| 5 | [Event-driven wait design](#5-event-driven-wait-design) |
| 6 | [Resource blocking](#6-resource-blocking) |
| 7 | [Implementation phases](#7-implementation-phases) |
| 8 | [Risks & validation](#8-risks--validation) |
| 9 | [Success metrics](#9-success-metrics) |

---

## 1. Baseline timing breakdown

Observed log sequence for project 374 (`https://xerabank.xerago.com`):

| Timestamp | Event | Elapsed |
|-----------|-------|---------|
| 18:06:07 | Scan started | 0s |
| 18:06:37 | AEP Web SDK scan result logged | ~30s |
| 18:06:38 | `Quick scan completed successfully in 30.3s` | 30.3s |

### Estimated time budget (current implementation)

| Component | Est. duration | % of total | Configurable? |
|-----------|---------------|------------|---------------|
| Playwright cold start (launch browser) | 3–5s | ~13% | Pool reuse |
| `page.goto` (domcontentloaded) | 2–8s | ~15% | Resource blocking |
| `wait_for_load_state("networkidle")` | 0–5s | ~17% | Remove / shorten |
| Fixed `asyncio.sleep(2)` after networkidle | 2s | ~7% | Replace with events |
| Cookie consent loop | 0–15s | ~5% | Cap selectors |
| Fixed `asyncio.sleep(3)` after cookies | 3s | ~10% | Replace with events |
| `wait_for_function` (if no early detection) | 0–5s | 0%* | Already skipped when Launch found |
| Scroll + mouse + sleeps (1+1s) | 2s | ~7% | Shorten |
| Fixed `asyncio.sleep(5)` final beacon wait | 5s | ~17% | Replace with events |
| JS evaluate + compile | <1s | ~3% | — |
| Browser cleanup | 1–2s | ~5% | Pool reuse |

\*For xerabank, Launch was detected early so `wait_for_function` was skipped.

### Hard-coded wait total (current)

```
2s (post-networkidle)
+ 3s (post-cookies)
+ 1s + 1s (scroll)
+ 5s (final beacon wait)
= 12 seconds minimum fixed sleep
```

Plus up to **5s networkidle** and **5s wait_for_function** when analytics is not detected early → **up to 22s** of waiting alone.

---

## 2. Root cause analysis

### Primary bottleneck: intentional fixed sleeps

The scanner was written defensively to allow delayed tag loading on consent-gated sites. Fixed sleeps guarantee coverage but burn time even when Launch/GTM are already confirmed from the network handler.

```text
Current flow (simplified):

goto → networkidle(5s) → sleep(2) → cookies → sleep(3) → maybe wait_for_function(5s)
     → scroll → sleep(1) → scroll → sleep(1) → sleep(5) → done
```

### Secondary bottleneck: full page load

No resource blocking — images, fonts, media, and third-party assets load fully. GTM-heavy sites often never reach `networkidle` within 5s, wasting the timeout without benefit.

### Tertiary bottleneck: cold browser per scan

Each scan calls `async_playwright().start()` and `chromium.launch()`. No shared browser pool.

### Cookie consent worst case

Up to **18 selectors** × **1000ms** visibility timeout each = **18s** possible delay if no popup exists and every selector is tried sequentially.

---

## 3. Optimization plan

### Priority 1 — Event-driven waits (high impact, low risk)

**Replace fixed sleeps with signal-based waits.**

Introduce `AnalyticsDetectionState` with an `asyncio.Event` set when any presence signal fires:

- `/b/ss/` beacon
- Launch / DTM script URL
- `/interact` or `/ee` request
- GTM / GA / Tealium network patterns

| Current | Planned |
|---------|---------|
| `networkidle` 5s + sleep 2s | `wait_for_signal(3s)` after `domcontentloaded` |
| sleep 3s after cookies | `wait_for_signal(2s)` if not yet detected |
| sleep 1s + 1s scroll | scroll + `wait_for_signal(1.5s)` |
| sleep 5s final | `wait_for_signal(2s)` or skip if already detected |

**Expected savings:** ~8–12s on typical sites.

### Priority 2 — Resource blocking (medium impact, low risk)

Block non-essential resource types via `page.route()`:

```python
BLOCKED_RESOURCE_TYPES = ("image", "font", "media")
```

Scripts, stylesheets, XHR/fetch, and documents still load — beacon and Launch detection unaffected.

**Expected savings:** 2–5s on image-heavy pages.

### Priority 3 — Remove or shorten `networkidle` (medium impact)

`networkidle` is unreliable on analytics-heavy sites (GTM, continuous polling). Prefer:

1. `wait_until="domcontentloaded"`
2. Optional short `load` wait (1s max)
3. Event-driven signal wait

**Expected savings:** 0–5s (often hits timeout today).

### Priority 4 — Cap cookie consent probing (medium impact)

| Current | Planned |
|---------|---------|
| 18 selectors × 1000ms | 5 selectors × 500ms |
| Always run full loop | Skip if analytics already detected |

**Expected savings:** 0–13s worst case; ~1–2s typical.

### Priority 5 — Browser pool (medium impact, higher complexity)

Keep one warm Chromium process; create isolated `BrowserContext` per scan.

| Approach | Pros | Cons |
|----------|------|------|
| Per-scan launch (current) | Simple, isolated | 3–5s overhead each run |
| Shared browser + new context | Faster repeat scans | Lifecycle management, memory |

**Defer to Phase 2** unless scan volume is high.

### Priority 6 — Optional HTTP pre-check (low priority)

Fast `GET` + HTML regex for `launch-*.min.js` / `googletagmanager.com` before Playwright. Only useful if we add a "instant hint" mode; not required for primary path.

### Priority 7 — Result caching (UX, not scan time)

Cache `results_json` per canonical domain for N minutes to avoid re-scanning unchanged URLs during onboarding retries.

---

## 4. Planned config tunables

Centralize in `services/quick_scan/config.py`. Override via environment variables where noted.

| Constant | Default | Env override | Description |
|----------|---------|--------------|-------------|
| `NAVIGATION_TIMEOUT_MS` | `60000` | `QUICK_SCAN_NAV_TIMEOUT_MS` | `page.goto` timeout |
| `POST_LOAD_SIGNAL_TIMEOUT_S` | `3.0` | `QUICK_SCAN_POST_LOAD_TIMEOUT_S` | Wait after domcontentloaded |
| `POST_COOKIE_SIGNAL_TIMEOUT_S` | `2.0` | `QUICK_SCAN_POST_COOKIE_TIMEOUT_S` | Wait after consent handling |
| `JS_WAIT_TIMEOUT_MS` | `3000` | `QUICK_SCAN_JS_WAIT_MS` | `wait_for_function` when no network signal |
| `FINAL_SIGNAL_TIMEOUT_S` | `2.0` | `QUICK_SCAN_FINAL_TIMEOUT_S` | Late beacon wait after scroll |
| `COOKIE_SELECTOR_TIMEOUT_MS` | `500` | — | Per-selector visibility timeout |
| `MAX_COOKIE_SELECTORS` | `5` | — | Max consent selectors to try |
| `BLOCKED_RESOURCE_TYPES` | `image, font, media` | `QUICK_SCAN_BLOCK_RESOURCES` | Comma-separated types |
| `SKIP_COOKIES_IF_DETECTED` | `true` | `QUICK_SCAN_SKIP_COOKIES_IF_DETECTED` | Skip consent when tags found |
| `SKIP_FINAL_WAIT_IF_DETECTED` | `true` | — | Skip final wait when beacons/Launch confirmed |

---

## 5. Event-driven wait design

```mermaid
flowchart TD
    A[page.goto domcontentloaded] --> B{signal already set?}
    B -->|No| C[wait_for_signal POST_LOAD_TIMEOUT]
    B -->|Yes| D[skip wait]
    C --> E{SKIP_COOKIES_IF_DETECTED?}
    D --> E
    E -->|No or not detected| F[handle_cookies capped]
    E -->|Yes and detected| G[skip cookies]
    F --> H[wait_for_signal POST_COOKIE_TIMEOUT]
    G --> I[DOM script fallback]
    H --> I
    I --> J{analytics_already_detected?}
    J -->|No| K[wait_for_function JS_WAIT_TIMEOUT]
    J -->|Yes| L[skip JS wait]
    K --> M[light scroll + mouse]
    L --> M
    M --> N{SKIP_FINAL_WAIT_IF_DETECTED?}
    N -->|No| O[wait_for_signal FINAL_TIMEOUT]
    N -->|Yes| P[skip]
    O --> Q[compile results]
    P --> Q
```

### `AnalyticsDetectionState` (planned)

```python
class AnalyticsDetectionState:
  beacon_urls: list[str]
  launch_scripts: list[str]
  # ... other collections
  _signal: asyncio.Event

  def on_request(self, url: str, resource_type: str) -> None:
      # pattern matching; call self._signal.set() on first hit

  def has_presence_signal(self) -> bool:
      return bool(beacons or launch or dtm or gtm network or ...)

  async def wait_for_signal(self, timeout_s: float) -> bool:
      if self.has_presence_signal():
          return True
      try:
          await asyncio.wait_for(self._signal.wait(), timeout=timeout_s)
          return True
      except asyncio.TimeoutError:
          return False
```

---

## 6. Resource blocking

### Implementation (planned `browser.py`)

```python
async def _install_resource_blocking(page) -> None:
    blocked = set(config.BLOCKED_RESOURCE_TYPES)

    async def handler(route):
        if route.request.resource_type in blocked:
            await route.abort()
        else:
            await route.continue_()

    await page.route("**/*", handler)
```

### What must NOT be blocked

| Resource type | Reason |
|---------------|--------|
| `script` | Launch, AppMeasurement, GTM loaders |
| `document` | Page HTML |
| `stylesheet` | May affect layout for consent buttons |
| `xhr` / `fetch` | Beacons, `/interact`, `/ee` |
| `other` | Some beacon requests |

### Validation sites

After enabling blocking, re-run quick scan on:

1. `xerabank.xerago.com` — Launch + GTM + AppMeasurement
2. A site with delayed consent-gated Launch
3. A site with AEP Web SDK `/interact` calls
4. A Tealium `utag.js` site

---

## 7. Implementation phases

### Phase 1 — Module extraction + quick wins (this sprint)

| Task | File(s) |
|------|---------|
| Add `scan_duration_seconds` column + migration | `migrations/add_quick_scan_duration_column.py`, `quick_scan_status_manager.py` |
| Persist duration on complete/fail | `status_manager.complete_scan()`, `fail_scan()` |
| Optional backfill from `results_json` | Same migration script |
| Create `services/quick_scan/` package | `config`, `detection`, `browser`, `cookies`, `scanner`, `runner`, `status_manager` |
| Extract router | `routers/quick_scan_routes.py` |
| Wire `main.py` | `include_router(quick_scan_routes.router)` |
| Event-driven waits | `detection.py`, `scanner.py` |
| Resource blocking | `browser.py` |
| Cap cookie selectors | `cookies.py` |
| Legacy shims | `quick_analytics_scan_service.py`, `quick_scan_status_manager.py` |
| Remove endpoints from `base_routes.py` | Avoid duplicate routes |

### Phase 2 — Pool & cache (follow-up)

| Task | Notes |
|------|-------|
| Shared Chromium pool | `QuickScanBrowserPool` singleton |
| Domain result cache | TTL 5–15 min in memory or DB |
| Structured PERF logs | `PERF Quick Scan: Xms` per sub-phase |

### Phase 3 — Observability

| Task | Notes |
|------|-------|
| Sub-phase timing in results | `timing_breakdown` JSON field |
| Dashboard / log aggregation | Compare p50/p95 via `scan_duration_seconds` column |
| Expose duration on status API | `GET .../status` when `COMPLETED` (optional) |
| Wire `cleanup_old_sessions()` | Prune by `last_update`; column retention independent of JSON |

---

## 8. Risks & validation

| Risk | Mitigation |
|------|------------|
| Missed delayed beacons after shorter waits | Keep 2s final signal wait when no beacon yet; scroll still triggers interactions |
| Consent-gated Launch not loading | Do not skip cookies when `SKIP_COOKIES_IF_DETECTED=false` or no Launch/beacon yet |
| Resource blocking breaks consent UI | Stylesheets not blocked; cookie step runs before aggressive shortening |
| False negative on Web SDK | `/interact`/`/ee` checked on every request; final second-pass over `all_requests` retained |
| Regression on slow CDN | `NAVIGATION_TIMEOUT_MS` remains 60s; only idle waits shrink |

### Test checklist

- [ ] Scan completes &lt; 15s on xerabank (Launch + GTM, no beacons initially)
- [ ] `launch_container_detected` still true when Launch in network
- [ ] `websdk_detected` true only when `/interact` or `/ee` present
- [ ] RSID extracted from `/b/ss/` when beacons fire
- [ ] DNS error returns friendly message
- [ ] Windows thread runner still works (`run_quick_scan_in_thread`)
- [ ] API poll flow unchanged for frontend
- [ ] No duplicate routes after router extraction
- [ ] `scan_duration_seconds` column equals `results_json.scan_duration_seconds` on complete

---

## 10. Duration storage reference

| Location | Field | Queryable without JSON? | Meaning |
|----------|-------|-------------------------|---------|
| `results_json` | `scan_duration_seconds` | No | Scanner source of truth (today) |
| `quick_scan_sessions` | **`scan_duration_seconds`** (planned) | **Yes** | Denormalized copy for SQL/ops |
| `results_json` | `scan_start_time` / `scan_end_time` | No | ISO timestamps from scanner |
| Session row | `start_time` / `completed_time` | Yes | API session wall clock (not scan-only) |

Use the **column** for performance dashboards; use **`results_json`** for full evidence and formatted duration (`scan_duration_formatted`).

---

## 9. Success metrics

| Metric | Baseline | Target (Phase 1) | Target (Phase 2) |
|--------|----------|------------------|------------------|
| p50 scan duration (known Launch site) | ~30s | **≤15s** | **≤10s** |
| Fixed sleep budget | 12s min | **≤4s** | **≤2s** |
| Cold browser overhead | 3–5s | 3–5s | **≤1s** (pool) |
| Detection accuracy (Launch/GTM/GA) | 100% on baseline | No regression | No regression |

### Logging format (planned)

```
PERF Quick Scan: total=12450ms browser_init=3200ms navigation=2100ms
  signal_waits=1800ms cookies=400ms js_check=50ms cleanup=900ms
  url=https://xerabank.xerago.com launch=True gtm=True beacons=0
```

---

## Related documents

- [Quick-Scan-Architecture.md](./Quick-Scan-Architecture.md) — module design and detection rules
- [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) — full audit pipeline (downstream of Quick Scan)
- [Adobe-Launch-CoPublish-Performance-Plan.md](./Adobe-Launch-CoPublish-Performance-Plan.md) — unrelated but similar performance-doc pattern

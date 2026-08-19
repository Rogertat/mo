# Codebase Gap Analysis

**Generated:** 2026-08-19  
**Scope:** Full-stack review of `Acclerator-XDR-Web-App` with emphasis on Page Scan, Deep Scan, heal/rollback history, and audit progress tracking.

---

## Executive Summary

The platform has **multiple parallel audit execution stacks** (legacy Celery consumer, in-process `ScanRouter`, durable Celery orchestration) that behave differently for the same user-facing scan types. This is the root cause of most reported inconsistencies.

**Chosen fix strategy:** Keep **`POST /api/run_audit`** + `celery_audit_consumer` (5 parallel Chromium via `AUDIT_RUN_AUDIT_PAGE_PARALLEL`). Fix latency, progress, and Deep Scan URL handoff in the consumer — do **not** migrate inspect starts to `/api/analytics-presence-audit/run`.

| Focus Area | Severity | Root Cause (one line) |
|------------|----------|------------------------|
| Page/Deep scan latency | **Critical** | Production cold-starts Chromium per page, runs ~67-key catalog with nav-restore loops; experiments reuse one browser with minimal interactions |
| Deep Scan instant failures | **High** | Deep Scan URL list not ready at `run_multi` time, or empty post-discovery inventory — not fixed by switching start endpoint |
| Heal/rollback history | **High** | Three independent stores (SQL, JSON autotag schema, browser localStorage) with no URL-normalized single source of truth |
| Progress tracking | **High** | Legacy path stamps only at page boundaries; progress UI ignores WebSocket; counter sources disagree |
| Broader codebase | **Critical–Medium** | Auth gaps, duplicate audit paths, feature-flag split-brain, ad-hoc migrations |

---

## 1. Page Scan & Deep Scan Latency — Why Experiments Were Fast

### 1.1 Observed Behavior

- **Page Scan** and **Deep Scan** routinely take **3–4+ minutes per page** in production (documented: audit 2967 mean 186s/page, audit 2880 ~25 min for 13 pages).
- **Experiments** (`backend/experiments/cdp-arch/`) completed comparable work in seconds-to-tens-of-seconds per page.

### 1.2 Experiment Architecture (Fast Path)

| Aspect | Experiment behavior |
|--------|---------------------|
| Browser lifecycle | **One** `uc.start(headless=True)` for entire run |
| Interactions | `page_view` + up to ~30 buttons + scroll |
| Page load wait | Fixed `asyncio.sleep(1.2–1.5s)` or CDP lifecycle event |
| Click navigation | Occasional `tab.get(url)` restore only when URL actually changed |
| Hooks | sendBeacon + fetch only |
| Consent | Simple selector click |
| Parallelism | Many tabs on **one** browser process |

**Key files:**
- `backend/experiments/cdp-arch/cdp_main.py`
- `backend/experiments/cdp-arch/interactive_scan.py`
- `backend/experiments/queue_log.py`

### 1.3 Production Architecture (Slow Path)

| Aspect | Production behavior |
|--------|---------------------|
| Browser lifecycle | **New Chromium per page** via `NodriverBrowserPool.checkout()` → `checkin()` in `run_cdp_interaction_slice()` |
| Celery bridge | `run_async_with_browser_loop()` creates a **new event loop and shuts down the pool after every task** |
| Interactions | Full platform catalog: **~67 keys** (`active_slice_keys()` in `aep_catalog.py`) |
| Page load wait | `wait_for_page_readiness()` — polls up to `AUDIT_PAGE_READINESS_MAX_S` (default 5s) |
| Navigation | Every `tab.get` wrapped with `AUDIT_PAGE_NAV_TIMEOUT_S=30s`; every eval with `AUDIT_CDP_EVAL_TIMEOUT_S=10s` |
| Beacon wait | `AUDIT_CDP_BEACON_WAIT_SECONDS=4.0` (durable path); legacy consumer uses 0.7s/0.35s |
| Click navigation | **No `prevent_navigation`** in `cdp_slice/runner.py`; `restore_url_if_needed()` after **every** control → `tab.get(original)` + **0.8s sleep** |
| Hooks | sendBeacon, fetch, history, data-layer, alloy, event collector, tracking collector, evidence collector |
| Consent | `apply_consent()` + optional `AUDIT_CONSENT_RECOLLECT` → wait + **`tab.reload()`** |
| Page budget | `AUDIT_PAGE_TOTAL_BUDGET_S=180s` per page |
| Warm-up | `warm_page_for_catalog()`: 5 scroll steps before catalog |

**Key files:**
- `backend/core/browser/nodriver_pool.py`
- `backend/core/audit/cdp_slice/runner.py`
- `backend/core/audit/cdp_slice/runtime.py` (`restore_url_if_needed`)
- `backend/core/audit/page_scan/cdp_runner.py` (`run_async_with_browser_loop`, `_shutdown_page_collection_loop`)
- `backend/core/interaction/cdp/action_engine.py` (has `prevent_navigation=True` but not wired in catalog path)

### 1.4 Root Causes (Ranked by Impact)

#### P0 — Per-page Chromium cold start + teardown

Each page in durable Celery (`scan_page_task`) and in-process CDP collection:

1. Creates a Windows Proactor event loop
2. Checks out a new Chromium from the pool
3. Runs the full interaction slice
4. Kills Chromium and shuts down the pool

Experiments amortize browser startup across all pages. Production pays **5–15s fixed overhead per page** before any interaction work.

#### P0 — Navigate-restore loop on link clicks

Six nav-prone catalog keys (`logo_home`, `menu_navigation`, `breadcrumb_navigation`, `image_click`, `text_link`, `hero_banner`) alone cost **~52s/page** on audit 2967 because:

- Native `el.click()` navigates away
- `restore_url_if_needed()` reloads the original URL with no bounded timeout
- Legacy `celery_audit_consumer.act()` has `stay_on_page` + `prevent_navigation=True` but **durable CDP slice does not use it**

Evidence: `true-measure_deep_scan_page_latency_issue.md`, `backend/core/celery_audit_consumer.py`, `backend/core/audit/cdp_slice/runtime.py`.

#### P1 — Full ~67-key catalog vs minimal interactions

Even with `AUDIT_DEEP_FAST_PROBES=true` (skips sibling INFO rows), production still **discovers and probes all keys**. SKIP rows alone cost ~43s/page via `pick()` (CDP query + visibility per node).

#### P1 — Celery per-task pool shutdown

```python
# backend/core/audit/page_scan/cdp_runner.py
def run_async_with_browser_loop(coro):
    loop = _new_page_collection_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        _shutdown_page_collection_loop(loop)  # pool.shutdown_all() every task
```

#### P2 — Heavier consent, hooks, and beacon waits

Durable path uses 4s beacon waits vs experiment 5s/legacy 0.7s — adds ~30s/page across many MISS probes but is secondary to nav-restore cost.

### 1.5 Latency Fix Priorities (minimal path — stay on `/api/run_audit`)

**Strategy:** Keep the simpler `celery_audit_consumer` + multi-Chromium model. Do **not** migrate inspect starts to `/api/analytics-presence-audit/run` — that path replaces in-task parallelism with separate Celery page workers and does not fix nav-restore latency.

| Priority | Change | Files | Verify |
|----------|--------|-------|--------|
| P0 | Wire `prevent_navigation=True` / `stay_on_page` for catalog clicks (pattern already in `act()`) | `celery_audit_consumer.py`, `cdp_slice/runtime.py` | Nav-prone keys (`logo_home`, `text_link`, …) ATTEMPT mean drops from ~9s |
| P0 | Bound `restore_url_if_needed` with timeout (mirror consumer `_restore_url` 8s cap) | `cdp_slice/runtime.py` | No 25-min page hangs on slow `tab.get` |
| P1 | Add interaction-level progress stamps inside `visit_page()` loop (not only page boundaries) | `celery_audit_consumer.py` | `/status` `progress_percentage` moves during long pages |
| P2 | Optional: reuse one browser sequentially across pages in same worker (close tab, not process) | `celery_audit_consumer.py` | 2nd page skips `chromium_launch_start` when sequential |
| — | **Keep** `AUDIT_RUN_AUDIT_PAGE_PARALLEL=true`, `AUDIT_RUN_AUDIT_PAGE_PARALLEL_N=5` | `page_parallel.py`, `env_defaults.py` | Up to 5 Chromium processes in one `run_multi` task |

**Not required for latency:** migrating to `/analytics-presence-audit/run`, enabling `AUDIT_DEEP_DURABLE_ORCHESTRATION`, or browser pool reuse across concurrent leases (blocked by nodriver websocket concurrency — see `nodriver_pool.py` header).

---

## 2. Page Scan vs Deep Scan — Shared Logic & Instant Failures

### 2.1 Are They Using the Same Core Audit Logic?

**Partially yes, partially no.** The answer depends on which execution path is active.

```
                    POST /api/analytics-presence-audit/run
                                    │
                    _schedule_presence_platform_audit()
                                    │
                         enqueue_scan_work()
                    ┌───────────────┴───────────────┐
                    │ AUDIT_DEEP_DURABLE_ORCHESTRATION=1 │
                    └───────────────┬───────────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
    orchestrate_page_scan    orchestrate_deep_scan   orchestrate_tag_scan
              │                     │
              │              discover_urls_task (Deep only)
              │                     │
              └──────────┬──────────┘
                         │
                   scan_page_task  ◄── SHARED
                         │
              execute_page_collection()
                         │
              collect_page_via_cdp()  ◄── SHARED
                         │
              run_cdp_interaction_slice()  ◄── SHARED
```

**Shared core (page collection):**

| Component | File |
|-----------|------|
| `collect_page_via_cdp()` | `backend/core/audit/page_scan/cdp_runner.py` |
| `run_cdp_interaction_slice()` | `backend/core/audit/cdp_slice/runner.py` |
| `scan_page_task` | `backend/core/jobs/audit_tasks.py` |
| Page ledger | `backend/core/audit/deep_scan/page_ledger.py` |

**Page Scan explicitly reuses Deep Scan helpers** (comment in `page_scan/service.py`).

**When durable orchestration is OFF** (`AUDIT_DEEP_DURABLE_ORCHESTRATION=false`, the default):

- `ScanRouter` runs in-process:
  - Page Scan → `PageScanService.run_page_scan()`
  - Deep Scan → `DeepScanService.run_deep_scan()` → `AuditOrchestrator` or CDP BFS

**Primary inspect path (frontend + manual runs):**

| Endpoint | Handler | Browser logic |
|----------|---------|---------------|
| `POST /api/run_audit` (single URL) | `celery_audit_consumer.handle()` | Per-page Chromium in `visit_page()` |
| `POST /api/run_audit` (multi/deep) | `celery_audit_consumer.handle_multiple_urls()` → `run_multi()` | Up to **5 parallel Chromium** (`AUDIT_RUN_AUDIT_PAGE_PARALLEL`, default ON); 67-key loop per page |

Frontend manual inspect (`startAnalyticsPresenceAudit` → `AuditApiService.runAnalyticsPresenceAudit`) calls **`POST /api/run_audit`**. Schedules use `/api/audit-schedules/{id}/run-now` → `_execute_presence_audit_run()` (different stack).

**Alternate path (schedules / optional durable — not the chosen fix target):**

| Endpoint | Handler | Browser logic |
|----------|---------|---------------|
| `POST /api/analytics-presence-audit/run` | `_execute_presence_audit_run()` → durable Celery or `ScanRouter` | Separate `scan_page_task` workers; no in-task 5-browser semaphore |

`POST /api/analytics-presence-audit/run` exists but is **not called by the inspect UI**. Moving inspect to it would **not** preserve the 5-Chromium-in-one-task model and does **not** directly fix nav-restore latency.

### 2.2 Divergence Points

| Stage | Page Scan | Deep Scan |
|-------|-----------|-----------|
| URL input | 1–5 explicit URLs | Single entry URL + optional list |
| Discovery | **Skipped** (`bfs_skipped=True`) | `discover_urls_task` → CDP BFS / sitemap / entry-only |
| URL policy | `normalize_audit_url()` only | **`UrlPolicy`**: same-domain, block `.pdf`/`.jpg`, max path segments, strip UTM |
| Interaction scope | User `interaction_scope` honored | In-process: forced `None` (full catalog) |
| Concurrency | Up to 5 parallel (`asyncio.gather`) | Celery page workers + domain gate (`AUDIT_TASK_PER_DOMAIN_CONCURRENCY=2`) |
| State machine | Minimal (ledger only) | Full FSM: CREATED → DISCOVERING → QUEUING → SCANNING → AGGREGATING → COMPLETE |
| Orchestrator abort | `abort_if_no_page_worker()` at start | **Not called** — may stall until watchdog |

### 2.3 Why Deep Scan Fails Instantly for Some URLs

| Cause | Mechanism | Page Scan affected? |
|-------|-----------|---------------------|
| **Enqueue preflight failure** | `check_enqueue_preflight()` — no broker, no orchestrator worker, no page worker | Yes (both) |
| **Page worker abort** | `abort_if_no_page_worker()` in `orchestrate_page_scan_task` only | Page Scan only (immediate FAILED) |
| **Discovery FSM race** | `discover_urls_task` returns `invalid_state:{state}` if FSM not in DISCOVERING/QUEUING/SCANNING | Deep only |
| **UrlPolicy exclusion** | Cross-domain, blocked extensions, path limits → URLs dropped during reconciliation | Deep only |
| **Empty inventory after discovery** | 0 reconciled URLs → fast PARTIAL/FAILED aggregate | Deep only |
| **Legacy `/api/run_audit` path** | Different browser loop; browser spawn `OSError`; navigation without timeout | Depends on API used |
| **CDP spawn failure** | `collect_page_via_cdp` catches and returns `{ok: false}` — Page Scan continues other pages | Per-page failure, not instant audit failure |

**Most likely scenarios for "Deep fails instantly, Page works on same URL" (on `/run_audit`):**

1. Deep Scan entered `run_multi` with **one URL** (discovery not finished or list not passed) while Page Scan sent explicit URLs.
2. **Empty URL list** after in-consumer discovery → fast finalize with 0 pages.
3. **Browser spawn `OSError`** on first page — instant task failure.
4. Schedule-triggered run used **`/run-now`** (durable path) while manual inspect used **`/run_audit`** — different behavior, not a reason to migrate manual inspect.

### 2.4 Recommendations (minimal path — stay on `/api/run_audit`)

| # | Change | Addresses |
|---|--------|-----------|
| 1 | Wire `prevent_navigation` / bound `restore_url` in consumer + CDP runtime | Latency (~52s/page nav keys) |
| 2 | Ensure Deep Scan passes **full discovered URL list** into `handle_multiple_urls` before `run_multi` | Instant fail / 0 pages |
| 3 | Stamp progress inside `visit_page()` key loop (`_stamp_run_audit_page_progress` + interaction fraction) | Progress frozen for minutes |
| 4 | Keep `AUDIT_RUN_AUDIT_PAGE_PARALLEL=true`, `N=5` | Multi-Chromium parallelism |
| 5 | Point schedules at `/run_audit` **or** align schedule stack separately — do not conflate with inspect fixes | Schedule vs inspect consistency |

**Explicitly not recommended** for inspect/page/deep fixes: migrating frontend to `/api/analytics-presence-audit/run`, enabling durable orchestration, or retiring `celery_audit_consumer`.

---

## 3. Heal/Rollback History Inconsistency

### 3.1 Problem Statement

The rendered UI shows **different heal/rollback history for the same URL** depending on which panel or API is consulted. There is **no `url_id` field** in the heal pipeline — association is via URL strings embedded in storage keys (`{url}::{category}::{scenario}::{index}`).

### 3.2 Three Parallel Stores

```
Heal/Rollback action
        │
        ├──► autotag JSON schema (adobe_heal_history / gtm_heal_history / aep_heal_manifest)
        │         └── read by: GET /api/autotag/by-project/{id}
        │         └── merged into row UI via audit-heal-records.ts
        │
        ├──► SQL project_heal_rollback_history table
        │         └── read by: GET /api/projects/{id}/heal-rollback-history
        │         └── shown in: project-heal-rollback-history.tsx dialog
        │
        └──► browser localStorage (audit_heal_records_{projectId})
                  └── optimistic UI state until backend merge
```

**The project dialog never reads JSON or localStorage. The row panel never reads the SQL API.**

### 3.3 API Comparison

| Dimension | Project SQL API | Autotag JSON API | Row UI (localStorage + merge) |
|-----------|----------------|------------------|-------------------------------|
| Primary key | `project_id` | `project_id` → config rows | `{url}::{rowKey}` |
| URL filter | ❌ Not filterable | URL in `row_keys` | Exact URL string match |
| `url_id` / `page_id` | ❌ | ❌ | ❌ |
| `audit_id` | ❌ Not stored | In verification metadata only | Stored but not used for filter |
| Rollback model | New `action=rollback` row; heal row unchanged | In-place `rolled_back` flag on heal entry | Single record with consolidated events |
| Platform coverage | GTM, Adobe, AEP (dual-write) | Separate JSON paths per platform | Platform-specific merge functions |
| History cap | API limit 200 | Last 30 entries per JSON array | Full localStorage until pruned |
| Cross-browser | ✅ Shared | ✅ Shared | ❌ Per-browser until merge |

### 3.4 Root Causes

1. **URL string mismatch** — heal keys written with `https://site.com/` but audit groups with `https://site.com` (no trailing slash) → row UI shows empty, project API still lists the heal.
2. **Rollback modeled differently** — SQL shows separate heal + rollback rows; row UI consolidates into one record.
3. **Silent dual-write failures** — JSON/localStorage succeed, SQL row missing → project API empty, row UI populated.
4. **AEP history location** — lives in `completion_details.aep_heal_manifest`, not in `adobe_heal_history` / `gtm_heal_history`; backfill script skips AEP.
5. **Merge dedupes by `implementation_id`** — truncated older config history disappears from row merge while SQL may still have it.
6. **Row merge skips in-flight/failed deploys** — `isBackendHealDeployRollbackReady()` filter excludes `running`/`failed`; SQL may have `heal_started`/`heal_failed`.
7. **Event consolidation** — row UI keeps at most one healed + one rolled_back event per `implementation_id`; SQL keeps every append.
8. **Project-scoped vs audit-scoped** — localStorage keyed by `projectId`, not `auditId`; new audit on same project shows prior heals.

### 3.5 Key Files

**Backend:**
- `backend/controllers/heal_history_controller.py`
- `backend/core/heal/project_history.py`
- `backend/models/heal_history.py`
- `backend/controllers/autotag_controller.py`
- `backend/core/heal/launch/core/history.py`
- `backend/core/platform/gtm/rollback.py`

**Frontend:**
- `frontend/components/project-heal-rollback-history.tsx`
- `frontend/components/audit-heal-status-cell.tsx`
- `frontend/lib/audit-heal-records.ts`
- `frontend/lib/audit-deploy-connection.ts`

### 3.6 Recommendations

1. **Single read path** for all UIs — SQL table enriched with manifest details, or dedicated history API.
2. **Store `page_url` (normalized), `audit_id`, and `row_keys`** explicitly on history rows.
3. **Normalize URLs at write time** using the same `normalizeUrl()` as audit grouping.
4. **On rollback, update or supersede the heal SQL row** (avoid stale `completed` heal next to `rolled_back`).
5. **Eliminate localStorage as source of truth** — use for optimistic UI only, reconcile immediately from backend.
6. **Backfill AEP + rollback rows**; monitor dual-write failures with alerting (not silent warn logs).
7. **Expose URL/row_keys in project history dialog** for operator correlation.

---

## 4. Audit Progress Tracking

### 4.1 Status Endpoints

| Endpoint | Role |
|----------|------|
| `GET /api/analytics-presence-audit/{session_id}/status` | **Primary** progress API |
| `GET /api/analytics-presence-audit/{session_id}/pages` | Durable page ledger (per-page queued/leased/completed/failed) |
| `GET /api/analytics-presence-audit/{session_id}/logs` | Session logs (mined for counters) |
| `GET /api/analytics-presence-audit/status/{task_id}` | **Stub** — always returns `NOT_APPLICABLE` |
| `WS /ws/audit/{session_id}` | Real-time updates (durable bridge) |

**Status payload construction** (`base_controller.py` → `get_audit_status`):

1. Load merged session logs
2. Parse log `data` for progress fields
3. If `RUNNING`: overlay `evidence_summary`, planned total, durable ledger
4. Map DB `overall_status` → poll status via `apply_realtime_overall_status()`

### 4.2 Progress Update Paths

| Path | Update mechanism | Granularity |
|------|------------------|-------------|
| Page Scan (in-process) | `ScanProgressTracker` → `stamp_live_progress_counters()` | Per-page + intra-page interactions |
| Deep Scan (in-process) | Discovery stamps + `ScanProgressTracker` | Discovery + per-page |
| Durable Celery | `scan_page_task` + Redis bridge + WebSocket | Per-page + ledger |
| **Legacy `/api/run_audit`** | `_stamp_run_audit_page_progress()` | **Page boundaries only** (~4 min gaps) |

**Legacy consumer does not use `ScanProgressTracker`** — progress appears frozen for minutes per page; frontend relies on **progress creep** (`audit-loading.tsx` → `applyRunningProgressCreep()`).

### 4.3 Frontend Polling

| Component | Mechanism | Interval |
|-----------|-----------|----------|
| `audit-loading.tsx` | HTTP `/status`, `/logs`, `/pages` | 2s |
| `audit-loading.tsx` | Progress creep when backend stalls | periodic |
| `audit/page.tsx` | Audit record + `/status` backoff | 800ms–15s |
| `audit-dashboard.tsx` | `getAuditBySessionId` only | 5s |
| `audit-results-real.tsx` | WebSocket + HTTP fallback | live |

**Gap: `audit-loading.tsx` does not use WebSocket** even though durable workers publish sub-2s updates.

### 4.4 Progress Tracking Gaps

| Gap | Impact | Location |
|-----|--------|----------|
| Legacy intra-page stall | Bar frozen for minutes; creep misleads user | `celery_audit_consumer.py`, `audit-loading.tsx` |
| Progress UI ignores WebSocket | 2s+ stale during durable scans | `audit-loading.tsx` vs `main.py` bridge |
| `total_urls` overwrite without max on read | Discovery shrink when sources disagree | `base_controller.py` ~6277–6330 |
| Ledger vs evidence race | Two writers on `evidence_summary` JSON | `durable_status.py`, `audit_progress_bridge.py` |
| WS vs HTTP percent mismatch | WS: `(completed+failed)/total`; HTTP: `completed` + interaction fraction | `audit-websocket.ts`, `durable_status.py` |
| Page ledger unavailable for Page Scan | No per-page grid when durable off | `base_controller.py` ~6531 |
| Dashboard doesn't use `/status` | Badge waits for `overall_status` flip, not live counters | `audit/page.tsx` |
| 404 status stub | Frontend treats missing `/status` as RUNNING 0% forever | `audit-api.ts` ~814–819 |
| Log completion vs DB RUNNING | UI stuck at 99% until DB catches up | `base_controller.py` |
| Progress creep ahead of backend | Misleading % on legacy long pages | `audit-loading.tsx` ~690 |
| Failed pages excluded from `completed_urls` | `inProgressUrls` math can go negative | `audit-loading.tsx` |

### 4.5 Recommendations (minimal path — `/run_audit` consumer)

| # | Change | Addresses |
|---|--------|-----------|
| 1 | Add interaction-level stamps inside `visit_page()` / `act()` loop (reuse `_stamp_run_audit_page_progress`) | Bar frozen for ~4 min/page |
| 2 | Unify counter merge on `/status`: `max()` for `total_urls` across logs and evidence | Wrong totals |
| 3 | Dashboard in-progress poll: call `/status` or check `evidence_summary.live_partial` | Stale "In Progress" badge |
| 4 | Reduce or gate progress creep when backend sends interaction counters | Misleading % ahead of backend |

Durable-only items (WebSocket in `audit-loading.tsx`, ledger `/pages` grid) apply only if schedules/durable path are adopted separately — not required for `/run_audit` inspect fixes.

---

## 5. Broader Codebase Gaps

### 5.1 Critical

| Gap | Path(s) |
|-----|---------|
| Unauthenticated XDR mapping CRUD (goals, KPIs, complete-details) | `backend/controllers/mapping_controller.py` |
| Unauthenticated audit read endpoints | `backend/controllers/base_controller.py` |
| Unauthenticated config file write to `scripts/config_example.py` | `backend/controllers/base_controller.py` |
| Next.js API route proxies complete-details without JWT | `frontend/app/api/projects/[projectId]/complete-details/route.ts` |
| Hardcoded Redis broker fallback `redis://10.100.21.224:6379/7` | `backend/core/celery_audit_consumer.py` |
| WebSocket continues on auth failure (audit progress leak) | `backend/controllers/websocket_controller.py` |

### 5.2 High — Architecture & Duplication

| Gap | Path(s) |
|-----|---------|
| Three parallel audit execution stacks | `scan_router.py`, `celery_audit_consumer.py`, `audit_celery_app.py`, `audit_tasks.py` |
| Legacy `core/deep_scan.py` stub still imported | `backend/core/deep_scan.py` |
| Dual FastAPI apps (`main.py` mounts `app.py`) | `backend/main.py`, `backend/app.py` |
| Durable orchestration **off by default** | `env_defaults.py` (`AUDIT_DEEP_DURABLE_ORCHESTRATION=false`) |
| Two separate Celery apps with different queues/brokers | `celery_audit_consumer.py`, `audit_celery_app.py` |
| AEP heal: API says "not implemented" while env can enable heal | `diagnosis_capabilities.py`, `env_defaults.py` |
| Adobe post-deploy re-audit: frontend hardcoded false, backend env exists | `audit-adobe-heal-config.ts`, `env_defaults.py` |
| Heal proof flags: frontend `VITE_*` vs backend `HEAL_RECHECK_*` — no shared contract | `heal-proof-policy-core.ts`, `env_defaults.py` |
| No Alembic / versioned migration chain (60+ ad-hoc scripts) | `backend/db/migration/` |
| Duplicate OAuth route returning mock token | `autotag_controller.py` (~326, ~2278) |

### 5.3 High — Test Coverage

| Gap | Path(s) |
|-----|---------|
| 321KB audit results UI — no component tests | `frontend/components/audit-results-real.tsx` |
| 59KB audit page — no unit tests | `frontend/app/audit/page.tsx` |
| 2088-line audit dashboard — lib helpers only | `frontend/components/audit-dashboard.tsx` |
| Mapping CRUD — no auth tests | `backend/controllers/mapping_controller.py` |
| WebSocket auth bypass — no tests | `backend/controllers/websocket_controller.py` |

### 5.4 Medium

| Gap | Path(s) |
|-----|---------|
| CDP multi-target attach/activate not done (Phase 5 TODO) | `target_manager.py`, `action_engine.py` |
| Broad `except Exception: pass` in discovery/ledger/watchdog | `discovery_batch.py`, `page_ledger.py`, `audit_watchdog.py` |
| Silent dual-write failures for heal history | `project_history.py`, heal history writers |
| Autotag debug/admin surfaces without auth | `autotag_controller.py` |
| Validation file download/logs without auth | `validation_controller.py` |
| Env var naming split: Vite `VITE_*` vs Next `NEXT_PUBLIC_*` / `BACKEND_URL` | `api-config.ts`, Next API routes |
| Schedule beat default OFF | `audit_celery_app.py` |
| Celery logs default OFF | `monitoring/logging_config.py` |
| Docs say AEP scroll/hover not implemented; code has probes | `docs/v1/`, `scroll_subtype_probes.py`, `hover_probe.py` |
| GTM heal/rollback marked not implemented in product notes | `docs/v1/rollback/Rollback-ProductNote.md` |

### 5.5 Low

| Gap | Path(s) |
|-----|---------|
| Deprecated re-export shims in frontend | `frontend/lib/auth.ts`, `static-audit-logs.ts` |
| Migration runner logs errors at INFO, returns False | `db/migration/run_migration.py` |
| Deprecated `get_db_with_retry` | `db/engine/engine.py` |
| Response-handling TODO in Launch engine | `audit/engines/launch.py` line ~4965 |
| Adobe Analytics not implemented in CTA engine | `cta_tracking_engine.py` |

---

## 6. Feature Flag & Environment Reference

Flags that materially change scan behavior and are easy to misconfigure:

| Flag | Default | Effect |
|------|---------|--------|
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | `false` | When off, scans run in-process; no durable ledger, no Celery page workers |
| `CDP_SCAN_TYPES_ENABLED` | `true` | When off, page/deep scan blocked; tag scan still routes |
| `AUDIT_BROWSER_ENGINE` | `nodriver` | Browser backend selection |
| `AUDIT_NODRIVER_MAX_BROWSERS` | `6` | Pool cap |
| `AUDIT_PAGE_WORKERS` | `4` | Durable page worker concurrency |
| `AUDIT_TASK_PER_DOMAIN_CONCURRENCY` | `2` | Domain-level serialization |
| `AUDIT_DEEP_FAST_PROBES` | varies | Skips sibling INFO rows but still probes all keys |
| `AUDIT_CDP_BEACON_WAIT_SECONDS` | `4.0` | Durable beacon wait |
| `AUDIT_RUN_AUDIT_BEACON_WAIT_S` | `0.7` | Consumer beacon wait |
| `AUDIT_RUN_AUDIT_PAGE_PARALLEL` | `true` | **Keep ON** — up to N pages in flight in one `/run_audit` task |
| `AUDIT_RUN_AUDIT_PAGE_PARALLEL_N` | `5` | In-flight Chromium cap (max 8) per `run_multi` |
| `AUDIT_PAGE_TOTAL_BUDGET_S` | `180` | Per-page wall clock cap (durable path only) |
| `AEP_HEAL_ENABLED` | off | Enables AEP heal paths despite capability API saying "not implemented" |

---

## 7. Priority Roadmap (minimal path — stay on `/api/run_audit`)

### Phase 1 — Latency & progress (1 sprint)

| # | Edit | File(s) |
|---|------|---------|
| 1 | Wire `prevent_navigation` / `stay_on_page` for nav-prone catalog clicks | `celery_audit_consumer.py`, `cdp_slice/runtime.py` |
| 2 | Bound `restore_url_if_needed` timeout (8s, match `_restore_url`) | `cdp_slice/runtime.py` |
| 3 | Interaction-level progress stamps in `visit_page()` loop | `celery_audit_consumer.py` |
| 4 | Confirm `AUDIT_RUN_AUDIT_PAGE_PARALLEL=true`, `N=5` | `env_defaults.py`, deployment |

### Phase 2 — Deep Scan reliability (1 sprint)

| # | Edit | File(s) |
|---|------|---------|
| 1 | Ensure full URL list reaches `run_multi` before parallel dispatch | `celery_audit_consumer.py` (discovery → `urls` handoff) |
| 2 | Fix `/status` counter merge (`max()` for `total_urls`) | `base_controller.py` |
| 3 | Unify heal/rollback history (single read path, normalized URL keys) | heal history stack — independent of start endpoint |

### Phase 3 — Hardening (ongoing)

| # | Edit |
|---|------|
| 1 | Lock down unauthenticated mapping/audit/validation endpoints |
| 2 | Add component tests for audit UI |
| 3 | Adopt versioned migrations |
| 4 | Align schedules with inspect stack **only if** product requires one engine (optional; not prerequisite for inspect fixes) |

**Not in roadmap:** migrate inspect UI to `/api/analytics-presence-audit/run`, enable durable orchestration, retire `celery_audit_consumer`.

---

## 8. Related Internal Documents

| Document | Relevance |
|----------|-----------|
| `true-measure_deep_scan_page_latency_issue.md` | Detailed audit 2967 latency analysis |
| `true-measure_fix_plan.md` | Proposed latency fixes |
| `true-measure_phase1_implementation_plan.md` | Phase 1 implementation plan |
| `true-measure_wrong_diagnosis_issue.md` | Prior misdiagnosis notes |
| `docs/PRODUCT_OVERVIEW.md` | Product context |
| `docs/v1/newdocs/TrueMeasure-Architecture-Executive-Brief.md` | Architecture overview |

---

## 9. File Index (Quick Reference)

### Scan execution
- `backend/core/audit/scan_router.py`
- `backend/core/audit/scan_types.py`
- `backend/core/audit/page_scan/service.py`
- `backend/core/audit/page_scan/cdp_runner.py`
- `backend/core/audit/deep_scan/service.py`
- `backend/core/audit/deep_scan/cdp_bfs_crawler.py`
- `backend/core/audit/deep_scan/url_policy.py`
- `backend/core/audit/cdp_slice/runner.py`
- `backend/core/audit/cdp_slice/runtime.py`
- `backend/core/jobs/enqueue_scan.py`
- `backend/core/jobs/audit_tasks.py`
- `backend/core/celery_audit_consumer.py`

### Progress
- `backend/controllers/base_controller.py` (status endpoint)
- `backend/core/audit/coverage/progress.py`
- `backend/core/audit/coverage/stamp.py`
- `backend/core/audit/deep_scan/durable_status.py`
- `backend/core/realtime/audit_progress_bridge.py`
- `frontend/components/audit-loading.tsx`
- `frontend/services/audit-websocket.ts`

### Heal history
- `backend/controllers/heal_history_controller.py`
- `backend/core/heal/project_history.py`
- `frontend/lib/audit-heal-records.ts`
- `frontend/components/project-heal-rollback-history.tsx`
- `frontend/components/audit-heal-status-cell.tsx`

### Experiments (reference fast path)
- `backend/experiments/cdp-arch/cdp_main.py`
- `backend/experiments/cdp-arch/interactive_scan.py`

# CDP Scan — Before Architecture vs Implemented Architecture

> **Source plan:** [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> **Detailed story audit:** [`CDP_PLAN_CODEBASE_AUDIT_REPORT.md`](./CDP_PLAN_CODEBASE_AUDIT_REPORT.md)  
> **As-of:** 2026-07-31  
> **Purpose:** One clear view of (1) architecture **before** CDP, (2) architecture **proposed** by the plan, (3) what the **codebase has implemented**, and (4) **phase % complete**.

---

## 1. Overall completion (summary)

| Measure | Percentage | Meaning |
|---------|------------|---------|
| **Code / story implementation** | **~93%** | Modules, flags, tests, UI, and prep for Phases 0–10 exist |

### Phase-by-phase completion

| Phase | Name | Code % | Status |
|------:|------|-------:|--------|
| 0 | Baseline & contracts | 85% | PARTIAL |
| 1 | Shared scan & verification foundation | 98% | DONE (code) |
| 2 | CDP runtime foundation | 95% | DONE (code) |
| 3 | Deep Scan discovery (BFS) | 95% | DONE (code) |
| 4 | Durable Deep Scan orchestration | 80% | PARTIAL |
| 5 | Interactions & journeys | 92% | DONE (code) |
| 6 | Aggregation & verification | 95% | DONE (code) |
| 7 | Deep UI & enterprise hardening | 90% | PARTIAL |
| 8 | Page Scan | 98% | DONE (code) |
| 9 | Tag Scan | 97% | DONE (code) |
| 10 | CDP browser (no Playwright used) | 95% | DONE |
| | **Overall (simple average of code %)** | **~86%** | |
| | **Overall (weighted toward product paths 1–3,5–6,8–9)** | **~93%** | |

```mermaid
flowchart LR
  D[Done - Phases 1 2 3 5 6 8 9 10]
  P[Partial - Phases 0 4 7]
  D --> P
```

---

## 2. Before architecture (pre-CDP / plan “Current Architecture”)

This is what the **implementation plan** described as the starting point (§6 Current Architecture) — Playwright presence audit, no scan-type products, no ledger/gate spine.

```text
Vite/React frontend
    |
    | POST /api/analytics-presence-audit/run
    v
FastAPI base_controller.py
    |
    | background thread / run_in_executor
    v
core/audit/orchestrator.py
    |
    +--> core/audit/crawler.py
    |      sitemap seeds + aiohttp/static-HTML BFS
    |
    +--> asyncio URL batches
    |
    +--> core/browser/pool.py
    |      Playwright Chromium pool
    |
    +--> core/audit/engines/{launch,gtm,aep}.py
           +--> CTA / form / discovery / probes
           +--> beacon / data-layer collection
    |
    +--> SQLModel audit/scenario records
    +--> in-process WebSocket manager

Separate path:
/api/validation/validate-sync → ExactValidationService (not wired to presence finish)
```

### Before — gaps called out by the plan

| Gap | Impact |
|-----|--------|
| Job owned by API process | Restart loses in-flight audits |
| No `scan_type` router | UI used `audit_depth` (single / 10 / 50 / all), not Deep / Page / Tag |
| HTTP/static BFS only | Misses SPA / JS-rendered routes |
| No durable per-page queue | Cannot scale Deep Scan safely |
| No coverage ledger / completeness gate | “Complete” not proven |
| ExactValidation disconnected | Presence and validation were separate products |

```mermaid
flowchart TD
  UI[Frontend audit_depth] --> API[base_controller thread]
  API --> ORCH[AuditOrchestrator]
  ORCH --> CRAWL[HTTP / sitemap crawler]
  ORCH --> PW[Playwright pool]
  PW --> ENG[Launch / GTM / AEP engines]
  ENG --> DB[(Audit DB)]
  ENG --> WS[In-process WebSocket]
  VAL[ExactValidation] -.->|separate path| DB
```

---

## 3. Proposed architecture (plan target)

This is what **`CDP_SCAN_IMPLEMENTATION_PLAN.md` §7** proposed to build.

```text
Vite/React frontend
    |
    | existing endpoint + additive scan_type
    v
FastAPI scan controller
    |
    v
Scan Router
    |
    +----------------------+----------------------+----------------------+
    |                      |                      |
    v                      v                      v
DEEP SCAN              PAGE SCAN              TAG SCAN
    |                      |                      |
    | CDP rendered BFS     | 1–5 supplied URLs    | public container discovery
    | + approved seeds     | no BFS               | Launch / GTM parsers
    v                      v                      v
Durable orchestrator   CDP page tasks         XDR mapper
Redis + Celery              |                      |
    |                       |                      |
    +-----------+-----------+----------------------+
                v
Host-local CDP browser supervisor (nodriver)
    + Network / data-layer collectors
    + interactions / journeys
                v
Audit Aggregator
    + Coverage Ledger
    + ExactValidationService
    + Completeness Gate
                v
DB + evidence_summary + WebSocket progress + coverage UI
```

### Proposed — design principles

| Principle | Plan intent |
|-----------|-------------|
| Three scan products | `deep_scan` / `page_scan` / `tag_scan` |
| CDP production browser | nodriver → Chromium DevTools Protocol |
| Rendered discovery | Deep Scan BFS after JS render |
| Durable Deep | Redis/Celery page workers, restart-safe |
| Shared page executor | Page Scan reuses Deep’s CDP page path |
| Verification spine | Ledger → ExactValidation → Completeness Gate |
| Playwright exit | Plan target was delete Playwright; **as-built:** CDP / nodriver is used — **no Playwright is used** |

```mermaid
flowchart TD
  UI[Frontend scan_type picker] --> API[Scan router]
  API --> DS[Deep Scan]
  API --> PS[Page Scan]
  API --> TS[Tag Scan]
  DS --> BFS[CDP rendered BFS]
  BFS --> FREEZE[Freeze inventory]
  FREEZE --> CDP[CDP page executor]
  PS --> CDP
  TS --> PARSE[Container parsers + XDR map]
  CDP --> FIN[Aggregator + Ledger + EV + Gate]
  PARSE --> FIN
  FIN --> OUT[DB / WS / Coverage UI]
```

---

## 4. Implemented architecture (what the codebase has now)

This is the **as-built** system after Phases 0–10 work in the repo.

### 4.1 High-level as-built

```text
Frontend (Vite/React)
  scan-type picker: Tag | Page | Deep
  progress: pages_found / pages_checked / pages_needing_retry / stage
  summaries: deep-scan-summary | page-scan-summary | tag-scan-summary
        |
        | POST /api/analytics-presence-audit/run  (+ scan_type)
        v
base_controller → ScanRouter
        |
   +----+----+----+
   |         |    |
   v         v    v
DeepScan  PageScan  TagScan
Service   Service   Service
   |         |        |
   | CDP BFS |        | container discovery
   | (when   |        | adobe/gtm/aep parsers
   | nodriver|        | xdr_mapper
   | on)     |        |
   v         v        |
 reconcile + freeze   |
   |         |        |
   +----+----+        |
        v             |
 CDP slice / page     |
 executor (nodriver)  |
        |             |
 journeys / safety    |
        |             |
 runtime_finish <-----+
   aggregator
   ExactValidation adapter
   completeness gate
   coverage ledger + stamp
        |
        v
 DB evidence_summary + WS progress
```

### 4.2 Key modules (implemented)

| Area | Location in codebase |
|------|----------------------|
| Scan types + validation | `backend/core/audit/scan_types.py` |
| Scan router | `backend/core/audit/scan_router.py` |
| Deep Scan service / BFS | `deep_scan/service.py`, `cdp_bfs_crawler.py`, `frontier.py` |
| Page Scan | `page_scan/service.py`, `page_scan/cdp_runner.py` |
| Tag Scan | `tag_scan/*` (discovery, parsers, mapper, verification) |
| CDP browser | `browser/cdp_browser_supervisor.py`, `nodriver_pool.py` |
| Collectors / waits | `cdp_network_collector.py`, `cdp_data_layer_collector.py`, `cdp_waits.py` |
| Interactions | `interaction/cdp/*`, `audit/cdp_slice/` |
| Journeys | `deep_scan/journey_executor.py` |
| Finish spine | `aggregation/runtime_finish.py`, `completeness_gate.py`, `coverage/ledger.py` |
| Durable jobs (flagged) | `core/jobs/audit_tasks.py`, `audit_celery_app.py`, `audit_dead_letter.py` |
| UI | `frontend/lib/scan-types.ts`, `audit-loading.tsx`, `*-summary.tsx` |

### 4.3 Browser runtime (as-built)

Live Deep / Page scans run on **CDP / nodriver**. **No Playwright is used.**

| Flag | Current effect |
|------|----------------|
| `AUDIT_BROWSER_ENGINE` | CDP / nodriver path active — Playwright not used |
| `AUDIT_DEEP_CDP_DISCOVERY` | `true` — CDP BFS for Deep Scan |
| `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES` | BFS inventory cap (raise for 700+ sites; code default 200) |
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | `false` — Deep Scan usually in-process, not Celery |
| `AUDIT_MAX_CONCURRENT_URLS` | Parallel URL audits (lower = stabler on large sites) |
| `CDP_BROWSER_MAX_RSS_MB` / `CDP_BROWSER_MAX_PAGES` | Chromium recycle thresholds |
| `CDP_SCAN_TYPES_ENABLED` | `true` — Page/Deep routing active |
| `CDP_BROWSER_CANARY_PERCENT` | Optional canary helper |

**Large sites (100–800+ pages):** in-process Deep Scan can stall after ~100–150 pages (Chromium memory / recycle / one hung URL blocking a batch). Prefer lower `AUDIT_MAX_CONCURRENT_URLS`, higher `CDP_BROWSER_MAX_RSS_MB`, and for production-scale runs enable durable orchestration with audit Celery workers.

### 4.4 Before → Proposed → Implemented (capability matrix)

| Capability | Before (plan) | Proposed (plan) | Implemented (codebase) |
|------------|---------------|-----------------|------------------------|
| Scan types Deep / Page / Tag | No | Yes | **Yes** (router + UI) |
| CDP / nodriver browser | No (Playwright only) | Yes | **Yes** — CDP used; **no Playwright used** |
| Rendered BFS discovery | No (HTTP BFS) | Yes | **Yes** (CDP rendered BFS) |
| Page Scan 1–5 URLs, no crawl | No | Yes | **Yes** (+ concurrency ≤5) |
| Tag Scan container assessment | No | Yes | **Yes** |
| Coverage ledger + gate | No | Yes | **Yes** |
| ExactValidation on runtime finish | Separate only | Wired | **Yes** (finish spine) |
| Durable Redis/Celery Deep | No | Yes | **Partial** (code exists, default OFF) |
| Deep UI progress / coverage | Depth-only | Plain-language coverage | **Yes** |
| Measured 50/200/800 SLA | N/A | Required Phase 7 | **No** (synthetic fixtures) |
| Browser used for scans | Playwright | CDP | **CDP / nodriver — no Playwright used** |

```mermaid
flowchart LR
  subgraph BEFORE[Before]
    B1[Playwright pool]
    B2[HTTP crawler]
    B3[audit_depth only]
  end
  subgraph PROPOSED[Proposed by plan]
    P1[CDP nodriver]
    P2[BFS + durable Celery]
    P3[Deep Page Tag + gate]
  end
  subgraph BUILT[Implemented now]
    I1[CDP nodriver]
    I2[BFS + ledger + gate]
    I3[Deep Page Tag UI]
    I4[Durable OFF by default]
    I5[No Playwright used]
  end
  BEFORE --> PROPOSED --> BUILT
```

---

## 5. Phase status detail

### Done (code) — ~93% of product architecture

| Phase | What was delivered |
|-------|--------------------|
| **1** | `scan_type` contract, execution ledger, coverage ledger, completeness gate, scan router, EV concurrency safety |
| **2** | CDP config, supervisor, network/data-layer collectors, waits, shadow harness, screenshots |
| **3** | URL policy, frontier, CDP BFS crawler, inventory reconciliation |
| **5** | Safety policy, CDP action engine, evidence window, journeys, cdp_slice + recorder |
| **6** | Aggregator, ExactValidation adapter, runtime_finish, gate persistence |
| **8** | Page Scan service/CDP runner, optional journey, UI + E2E |
| **9** | Tag Scan discovery/parsers/mapper/verification + UI |

### Partial — remaining production proof

| Phase | Code exists? | What’s still open |
|-------|--------------|-------------------|
| **0** | Contracts, ADR, capture scripts | Measured baseline runs (`runs: []`) |
| **4** | Celery app, page/discovery tasks, DLQ, progress bridge | Durable default OFF; production kill/resume soak |
| **7** | Scan picker, progress UX, coverage UI, inventory cache | Measured 50/200/800 SLA (files still `synthetic_fixture`) |

### Phase 10 — browser in use

Scans run on **CDP / nodriver**. **No Playwright is used.**

---

## 6. How to read the percentages

**Architecture / code complete ≈ 93%** means the CDP scan architecture described in the plan is largely built (Deep / Page / Tag, BFS, ledger, gate, UI).

**Browser:** CDP / nodriver is used — **no Playwright is used.**

Remaining open proof work: Phase 0 baselines, Phase 7 measured SLAs, Phase 4 durable soak.

### Remaining production cutover steps

1. Capture real Phase 0 baselines (3 runs per workload) if still needed for comparison.  
2. Enable and soak `AUDIT_DEEP_DURABLE_ORCHESTRATION=true` (kill/resume + DLQ).  
3. Replace synthetic 50/200/800 fixtures with measured CDP Deep runs.  
4. Optional: canary % helper for rollout controls.
---

## 7. Related documents

| Document | Role |
|----------|------|
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full phase plan (before §6, proposed §7) |
| [`CDP_PLAN_CODEBASE_AUDIT_REPORT.md`](./CDP_PLAN_CODEBASE_AUDIT_REPORT.md) | Story-by-story IMPLEMENTED / PARTIAL / NOT_IMPLEMENTED |
| [`DEEP_AND_PAGE_SCAN_FLOW.md`](./DEEP_AND_PAGE_SCAN_FLOW.md) | Simple Deep vs Page flow + architecture |
| [`CDP_PHASE10_CUTOVER_CHECKLIST.md`](./CDP_PHASE10_CUTOVER_CHECKLIST.md) | CDP browser cutover checklist |
| [`TAG_SCAN_SYSTEM_ANALYSIS.md`](./TAG_SCAN_SYSTEM_ANALYSIS.md) | Tag Scan design vs code |

---

**Bottom line:**  
**Before** = Playwright + HTTP crawl + `audit_depth`.  
**Proposed** = CDP + Deep/Page/Tag + durable Deep + ledger/gate.  
**Implemented** ≈ **93% of that architecture in code**.  
**Browser:** CDP / nodriver is used — **no Playwright is used**.
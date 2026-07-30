# CDP Scan — Architecture Before / After & Implementation Reality

> **Audience:** Architects, tech leads, product owners  
> **Sources:**  
> - Before: [`Target-Logical-Architecture.md`](../Target-Logical-Architecture.md)  
> - Proposed: [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> - Reality: live code under `Acclerator-XDR-Web-App/` (audited against repo, not the plan’s progress tracker)  
> **Verdict in one line:** Tag Scan + scan-type UI are real; Deep/Page are mostly a façade over the old Playwright crawl; the CDP durability/verification spine is largely missing — but routing shell, Celery scaffold, and opt-in CDP modules exist as partial foundations.

**Gap checklist & step-by-step plan:** [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md)  
**Pending backlog:** [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md)

---

## Table of Contents

1. [Architecture Before CDP](#1-architecture-before-cdp)
2. [Proposed Architecture With CDP](#2-proposed-architecture-with-cdp)
3. [Implementation Status Grid](#3-implementation-status-grid)
4. [Phase Scorecard](#4-phase-scorecard)
5. [Honest Bottom Line](#5-honest-bottom-line)
6. [Documentation Map](#6-documentation-map)

---

## 1. Architecture Before CDP

This is the **TO-BE platform layout** from `Target-Logical-Architecture.md` — the product architecture **before** the CDP Scan rearchitecture was layered on. It is a **platform-plugin orchestration model** (Launch / GTM / AEP), not a scan-type / CDP / ledger model.

### 1.1 What “before” meant

| Concern | Before-CDP design |
|---------|-------------------|
| Product loop | Create → Scan → Define Goals → Configure → Audit → Heal → Prove → Validate → Monitor |
| Platform model | `PlatformRegistry` + plugins under `core/platform/{launch,gtm,aep_websdk}/` |
| Browser for audits | Playwright Chromium pool (`core/browser/pool.py`) |
| Discovery | Sitemap seeds + HTTP/static-HTML BFS (`core/audit/crawler.py`) — **not** rendered JS discovery |
| Jobs | In-process / in-memory (`core/jobs/`, `run_in_executor`) — **no Redis for audits** |
| Realtime | In-process WebSocket manager (`core/realtime/`) |
| Validation | Separate XRapper path (`ExactValidationService`) — **not** wired into presence audit |
| Scan types | None — UI used `audit_depth` (single / 10 / 25 / 50 / 100 / all) |
| Completeness proof | None — finish ≠ “every declared URL/interaction accounted for” |

### 1.2 Before — ASCII component diagram

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                     FRONTEND (Vite + React SPA)                              │
│  Dashboard │ Audit (audit_depth) │ Configure │ Validate │ Settings           │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ HTTPS / WSS + JWT
┌───────────────────────────────────▼─────────────────────────────────────────┐
│  middleware/ (JWT, RBAC)  →  controllers/ (thin HTTP)                        │
│  base │ autotag │ quick_scan │ validation │ websocket │ …                    │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼─────────────────────────────────────────┐
│                         core/ (domain)                                       │
│                                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │ quick_scan  │  │  contract   │  │   audit     │  │    interaction      │ │
│  │ orchestrator│  │ xdr, goals  │  │ orchestrator│  │ probes, CTA, form   │ │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
│         │                │                │                     │            │
│         └────────────────┴────────────────┴─────────────────────┘            │
│                                    │                                         │
│                    ┌───────────────▼───────────────┐                         │
│                    │     platform/registry.py      │                         │
│                    └───────────────┬───────────────┘                         │
│         ┌──────────────────────────┼──────────────────────────┐              │
│         ▼                          ▼                          ▼              │
│  ┌─────────────┐           ┌─────────────┐           ┌─────────────┐        │
│  │   launch/   │           │    gtm/     │           │ aep_websdk/ │        │
│  │ audit heal  │           │ audit heal  │           │ audit heal  │        │
│  │ proof roll  │           │ proof roll  │           │ proof roll  │        │
│  └──────┬──────┘           └──────┬──────┘           └──────┬──────┘        │
│         └──────────────────────────┼──────────────────────────┘              │
│                                    │                                         │
│  heal/orchestrator → proof/runner → rollback/orchestrator                    │
│  deploy/ │ validate/ (XRapper, separate) │ governance/ │ browser/ (PW pool) │
│  jobs/ (in-memory) │ realtime/ (in-process WS)                               │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         ▼                          ▼                          ▼
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────────────┐
│  models/        │      │  db/engine      │      │  EXTERNAL                │
│  SQLModel DTOs  │      │  MySQL/SQLite   │      │  Adobe │ GTM │ AEP       │
└─────────────────┘      └─────────────────┘      │  Playwright Chromium     │
                                                   └─────────────────────────┘

AUDIT PATH (pre-CDP):
  POST /api/analytics-presence-audit/run
       → base_controller (thread / run_in_executor)
       → AuditOrchestrator
            → crawler (sitemap + HTTP BFS)
            → Playwright pool
            → engines/{launch,gtm,aep} + interaction engines
            → DB scenarios + in-process WebSocket
```

### 1.3 Before — known gaps (why CDP plan existed)

```text
- API-process owns the job (restart = lost work)
- No scan_type router (Deep / Page / Tag)
- No rendered full-depth crawl for SPAs
- No durable per-page queue (Redis/Celery)
- No unified coverage ledger / completeness gate
- ExactValidation disconnected from presence audit
- UI depth choices ≠ outcome-oriented scan products
```

---

## 2. Proposed Architecture With CDP

From `CDP_SCAN_IMPLEMENTATION_PLAN.md` §6–§9. This is the **intended** state after Phases 0–10 — **not** what shipped.

### 2.1 Proposed — ASCII component diagram

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                     FRONTEND (Vite + React SPA)                              │
│  Scan-type picker: Tag Scan │ Page Scan │ Deep Scan                          │
│  Coverage UI + additive progress fields                                      │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ existing endpoint + additive scan_type
┌───────────────────────────────────▼─────────────────────────────────────────┐
│  FastAPI  →  Scan Router                                                     │
│                                                                              │
│       +----------------------+----------------------+----------------------+ │
│       |                      |                      |                      | │
│       v                      v                      v                      | │
│   DEEP SCAN              PAGE SCAN              TAG SCAN                   | │
│   CDP rendered BFS       1–5 supplied URLs      locate public container    | │
│   + approved seeds       no BFS                 fetch Launch/GTM/AEP files | │
│       |                      |                      |                      | │
│       v                      v                      v                      | │
│   Durable orchestrator   CDP page tasks         container parser           | │
│   Redis + Celery              |                 XDR config mapper          | │
│   page work queue             |                      |                      | │
│       |                      |                      |                      | │
│       +----------+-----------+----------------------+                      | │
│                  |                                                         | │
│                  v                                                         | │
│   Host-local CDP browser supervisor (nodriver)  ←── Tag may skip browser   | │
│       + isolated context/tab per page                                      | │
│       + CDP Network events / beacon hooks                                  | │
│       + Runtime.evaluate (data layers)                                     | │
│       + forms, CTAs, scroll, frames, popups, tabs                          | │
│       + authorized journeys                                                | │
│                  |                                                         | │
│                  v                                                         | │
│   Audit Aggregator                                                         | │
│       +--> Coverage Ledger                                                 | │
│       +--> ExactValidationService                                          | │
│       +--> Existing audit logics (engines / platforms)                     | │
│       +--> Completeness Gate (complete | partial | failed)                 | │
│                  |                                                         | │
│                  v                                                         | │
│   Existing audit/scenario DB                                               | │
│   + additive execution/ledger tables                                       | │
│   + evidence_summary.{scan_type, coverage_summary, completeness_status,    | │
│                       validation_status}                                   | │
│   + WebSocket (existing types + additive progress)                         | │
└────────────────────────────────────────────────────────────────────────────┘

BROWSER OWNERSHIP (proposed Deep Scan workers):
  API process
      → audit Celery queues in Redis
      → N page-worker processes
           → one asyncio loop + one CDP supervisor + one Chromium per worker
           → one active page task per worker
           → isolated tab per page (no shared Python browser objects)
```

### 2.2 Proposed verification spine

```text
Evidence collection
        │
        v
Coverage Ledger   (discovered / eligible / attempted / executed / observed / skipped / failed)
        │
        v
ExactValidationService   (runtime or container evidence vs XDR)
        │
        v
Existing audit logics
        │
        v
Completeness Gate   → complete | partial | failed
        │
        v
Persist + WebSocket + UI + export
```

### 2.3 Proposed scan products

| Scan type | Intent |
|-----------|--------|
| **Deep Scan** | Full declared inventory via **CDP-rendered BFS** + durable page queue + ledger/gate |
| **Page Scan** | 1–5 URLs, same CDP page executor, **no** site-wide BFS |
| **Tag Scan** | Public container artifact assessment vs XDR — **not** per-page runtime proof |

### 2.4 Delivery order (plan)

Deep-first: Phase 0 → foundations → CDP runtime → discovery → Celery durability → interactions → aggregation → UI hardening → Page Scan → Tag Scan → Playwright retirement.

*(Code reality diverged: Tag Scan shipped early; Deep/Page durability did not.)*

---

## 3. Implementation Status Grid

**Status legend**

| Status | Meaning |
|--------|---------|
| **DONE** | Production-wired end-to-end; used by real audit/API/UI paths |
| **PARTIAL** | Code exists but incomplete, opt-in only, façade, or not meeting plan intent |
| **NOT DONE** | Planned module / behaviour absent or experiment-only |

Be clear: **PARTIAL ≠ “almost done.”** Several PARTIAL rows are branding wrappers over the old path.

### 3.1 Product & routing

| Item | Status | Reality (code evidence) |
|------|--------|-------------------------|
| Additive `scan_type` on `POST /api/analytics-presence-audit/run` | **DONE** | Schema + controller accept `page_scan` / `tag_scan` / `deep_scan` |
| `entry_url` alias + url/entry consistency check | **DONE** | `core/audit/scan_types.py` |
| Frontend scan-type picker + wizard copy | **DONE** | `components/ui/scan-type-picker.tsx`, `audit-depth-dialog.tsx` |
| Schedule UI sends `scan_type` | **DONE** | `app/schedule/page.tsx` |
| `ScanRouter` | **PARTIAL** | Routes all three types (`tag_scan`, `deep_scan`, `page_scan`); still `run_in_executor` / in-process threads — **not** durable |
| Feature-flagged ScanRouter cutover | **NOT DONE** | No `CDP_SCAN_TYPES_ENABLED` gate; explicit `scan_type` routes immediately |
| `journeys` request field | **NOT DONE** | On schema; validation only — **no runtime execution** |
| `inventory_seeds` request field | **PARTIAL** | Consumed on Deep Scan CDP path when `AUDIT_DEEP_CDP_DISCOVERY=1` |

### 3.2 Scan pipelines

| Item | Status | Reality |
|------|--------|---------|
| **Tag Scan** (discover → fetch → parse → XDR map → persist → FE) | **DONE** | `core/audit/tag_scan/*` + `TagScanService` via `ScanRouter`; FE `tag-scan-results.ts` |
| Tag Scan ExactValidation | **DONE** | `core/audit/tag_scan/exact_validation_adapter.py`; `TagScanService` sets `validation_status`, `exact_validation_run`, `exact_validation_pass` |
| Tag Scan unified CoverageLedger / CompletenessGate | **DONE** | `core/audit/coverage/tag_scan_ledger.py`, `completeness_gate.py` |
| **Page Scan** as dedicated CDP 5-URL product | **PARTIAL** | `PageScanService` + `ScanRouter` entry path exist; still delegates to **legacy** `AuditOrchestrator` |
| **Deep Scan** as durable CDP rendered-BFS product | **PARTIAL** | `DeepScanService` defaults to `create_comprehensive_audit(..., audit_depth="all")`; opt-in CDP BFS + durable prep behind flags |
| Deep Scan Redis/Celery page workers | **PARTIAL** | `audit_celery_app.py` + `audit_tasks.py` exist; default OFF; `scan_page_task` is stub; API still in-process |
| CDP-rendered BFS discovery (production) | **PARTIAL** | Default: `crawler.py` (HTTP/sitemap); opt-in: `deep_scan/cdp_bfs_crawler.py` when `AUDIT_DEEP_CDP_DISCOVERY=1` + nodriver |

### 3.3 CDP / browser runtime

| Item | Status | Reality |
|------|--------|---------|
| Playwright still default production browser | **DONE** *(as AS-IS fact)* | `AUDIT_BROWSER_ENGINE` defaults to `playwright` |
| Nodriver pool | **PARTIAL** | `core/browser/nodriver_pool.py` — opt-in only |
| `cdp_slice` interaction runtime (67-key catalogs) | **PARTIAL** | Real code; wired when `AUDIT_BROWSER_ENGINE=nodriver`; replaces PW engines for that run — **not** plan’s full page executor + ledger + EV |
| Host-local CDP browser supervisor (Celery worker topology) | **PARTIAL** | `cdp_browser_supervisor.py` exists; **not wired** to audit path or Celery workers |
| Shadow comparison harness (PW vs CDP parity) | **NOT DONE** | No production `cdp_shadow_compare`; PoC compare not cutover evidence |
| Backend Playwright retirement (Phase 10) | **NOT DONE** | PW remains primary across audit/heal/proof paths |

### 3.4 Verification spine (plan §9)

| Item | Status | Reality |
|------|--------|---------|
| Coverage Ledger service + durable rows | **PARTIAL** | Tag Scan: in-memory + JSON persist; Deep/Page: `ledger.py` + DB models exist — **not wired** to runtime |
| Completeness Gate (Deep/Page/Tag shared rules) | **PARTIAL** | Tag Scan gate wired; Deep/Page gate functions exist in `completeness_gate.py` — **not called** on finish path |
| ExactValidation on runtime audit path | **NOT DONE** | `aggregation/exact_validation_adapter.py` exists; test-only; orchestrator sets `validation_status=not_run` |
| `completeness_status` / `validation_status` / rich `coverage_summary` on Deep/Page | **PARTIAL** | `stamp_runtime_scan_metadata` sets completeness + coverage (URL-count rules); **no** `validation_status` |
| Ledger invariants + gate thresholds (5% partial, etc.) | **PARTIAL** | Implemented + unit-tested in `completeness_gate.py`; **not applied** in production finish path |

### 3.5 PoC / Phase 0 foundations

| Item | Status | Reality |
|------|--------|---------|
| Pre-Phase-0 nodriver PoC | **PARTIAL** | `backend/experiments/cdp-arch/` — disposable; **not** imported by production audit |
| Phase 0 baselines / workload profiles / GO-NO-GO ADR | **NOT DONE** | No approved benchmark package meeting plan exit gate |
| Persistent scan execution state / leases / restart safety | **PARTIAL** | In-memory `page_ledger.py` + optional Redis state machine behind `AUDIT_DEEP_DURABLE_ORCHESTRATION`; DB lease columns exist — no production writes; restart still loses in-process work |

### 3.6 Docs honesty check

| Claim | Status |
|-------|--------|
| Plan progress tracker reflects codebase | **ALIGNED** (synced 2026-07-30, Step 1) — see `CDP_SCAN_IMPLEMENTATION_PLAN.md` §1 progress tracker |
| Tag Scan verification contract (TS-0) | **DONE** — see [`cdp-scan-contract.md`](./cdp-scan-contract.md) |
| Tag Scan coverage ledger (TS-1) | **DONE** — `core/audit/coverage/tag_scan_ledger.py` |
| Tag Scan completeness gate (TS-2) | **DONE** — `core/audit/coverage/completeness_gate.py` |
| ExactValidation concurrency safety (TS-3) | **DONE** — `core/validate/exact_validation_result.py`, audit-scoped output |
| Tag Scan ExactValidation adapter (TS-4) | **DONE** — `core/audit/tag_scan/exact_validation_adapter.py` |
| Tag Scan service verification wiring (TS-5) | **DONE** — `_build_verification_outcomes()` in `TagScanService`; real `validation_status` + EV flags persisted |
| Tag Scan frontend verification UI (TS-6) | **DONE** — `tag-scan-summary.tsx`, `tag-scan-results.ts` helpers, export fields |
| Tag Scan verification test gate (TS-7) | **DONE** — `test_tag_scan_verification_exit_gate.py`, `run_tag_scan_verification_test_gate.ps1` (BE/FE) |
| “Deep Scan implemented” if UI label exists | **OVERCLAIM** — backend is legacy `audit_depth="all"` |
| “CDP migration underway” because nodriver flag exists | **OVERCLAIM** — default is still Playwright; no parity gate, no retirement |

### 3.7 Scaffold inventory (reuse — do not rebuild)

These modules exist in the repo but are **not production cutover**. Extend them in later steps; do not duplicate.

| Module | Path | Wired? | Env / flag |
|--------|------|--------|------------|
| Scan router | `backend/core/audit/scan_router.py` | Yes (in-process) | — |
| Page Scan service | `backend/core/audit/page_scan/service.py` | Yes → legacy orchestrator | — |
| Deep Scan service | `backend/core/audit/deep_scan/service.py` | Yes → legacy orchestrator | — |
| CDP BFS crawler | `backend/core/audit/deep_scan/cdp_bfs_crawler.py` | Opt-in | `AUDIT_DEEP_CDP_DISCOVERY=1` + nodriver |
| Inventory reconciler | `backend/core/audit/deep_scan/inventory_reconciler.py` | Opt-in (with BFS) | same |
| Inventory cache | `backend/core/audit/deep_scan/inventory_cache.py` | Opt-in (with BFS) | same |
| Durable orchestrator | `backend/core/audit/deep_scan/orchestrator.py` | Opt-in prep only | `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` |
| State machine | `backend/core/audit/deep_scan/state_machine.py` | Opt-in | same |
| In-memory page ledger | `backend/core/audit/deep_scan/page_ledger.py` | Tests + durable prep | same |
| Journey runner | `backend/core/audit/deep_scan/journey_runner.py` | **No** (tests only) | — |
| Celery audit app | `backend/core/jobs/audit_celery_app.py` | **No** (scaffold) | workers started manually |
| Audit tasks | `backend/core/jobs/audit_tasks.py` | **No** (`scan_page` stub) | `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` |
| Execution DB models | `backend/models/scan_execution.py` | **No** (test writes only) | — |
| Coverage ledger (generic) | `backend/core/audit/coverage/ledger.py` | **No** | — |
| Deep/Page gate functions | `backend/core/audit/coverage/completeness_gate.py` | Tag only | — |
| Runtime metadata stamp | `backend/core/audit/coverage/stamp.py` | Deep/Page (URL-count rules) | — |
| Runtime EV adapter | `backend/core/audit/aggregation/exact_validation_adapter.py` | **No** (tests only) | — |
| Audit aggregator | `backend/core/audit/aggregation/audit_aggregator.py` | Nodriver per-URL only | `AUDIT_BROWSER_ENGINE=nodriver` |
| CDP interaction slice | `backend/core/audit/cdp_slice/*` | Opt-in | `AUDIT_BROWSER_ENGINE=nodriver` |
| Nodriver pool | `backend/core/browser/nodriver_pool.py` | Opt-in | same |
| CDP browser supervisor | `backend/core/browser/cdp_browser_supervisor.py` | **No** | — |
| Progress bridge | `backend/core/realtime/audit_progress_bridge.py` | Opt-in | `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` |
| Nodriver PoC | `backend/experiments/cdp-arch/` | **No** (disposable) | — |

---

## 4. Phase Scorecard

Against the plan’s Phase 0–10 tracker, using **code wiring** (not the stale table in the plan doc):

| Phase | Plan intent | Score | Notes |
|-------|-------------|-------|-------|
| Pre-0 PoC | Nodriver feasibility | **PARTIAL** | `experiments/cdp-arch/` + opt-in production modules |
| 0 | Baselines, safety, GO/NO-GO | **NOT DONE** | |
| 1 | scan_types, ledger, gate, execution DB, router | **PARTIAL** | Routing + Tag path done; DB writes + Deep/Page gate wiring missing |
| 2 | CDP runtime + shadow compare | **PARTIAL** | Opt-in `cdp_slice` + supervisor scaffold; shadow **missing** |
| 3 | Rendered BFS discovery | **PARTIAL** | Opt-in `cdp_bfs_crawler.py`; not default |
| 4 | Durable Redis/Celery Deep Scan | **PARTIAL** | Celery scaffold + flags; no production cutover |
| 5 | CDP interaction/journey parity | **NOT DONE** | Opt-in slice ≠ this phase; `journey_runner` unwired |
| 6 | Aggregation + ExactValidation + gates | **NOT DONE** | Foundation code exists; unwired |
| 7 | Deep UI + 50/200/800 acceptance | **NOT DONE** | FE labels only |
| 8 | Page Scan product | **PARTIAL** | Entry path + wizard; legacy execution |
| 9 | Tag Scan | **DONE** | |
| 10 | Playwright removal | **NOT DONE** | |

---

## 5. Honest Bottom Line

### What you actually have

1. **A real Tag Scan product** — container discovery/parse/XDR mapping, API + UI, full verification spine.
2. **A scan-type routing shell** — users pick Deep / Page / Tag; `ScanRouter` routes all three; Deep and Page still run the **old Playwright + crawl** engine underneath.
3. **Partial CDP scaffolding** — opt-in `cdp_slice`, `cdp_bfs_crawler`, Celery tasks, DB models, gate functions — useful engineering, not production cutover.
4. **Verification/durability spine incomplete for Deep/Page** — Tag Scan has ledger + gate + EV; Deep/Page lack runtime EV, durable workers, and production gate wiring.

### What leadership should not believe

- That Deep Scan is the planned durable CDP rendered-BFS product. **It is not (yet).**  
  Evidence: `backend/core/audit/deep_scan/service.py` → default `create_comprehensive_audit(..., audit_depth="all")`; CDP BFS only when flags on.
- That Page Scan is a dedicated five-URL CDP package. **It is not (yet).**  
  Evidence: `PageScanService` exists but delegates to `AuditOrchestrator`.
- That the product “runs on CDP now.” **Default path is still Playwright.**
- That Celery audit workers are live. **Scaffolding exists; production still in-process.**

### Architecture relationship (simple)

```text
BEFORE (Target Logical Architecture)
  = one lifecycle × platform plugins × Playwright audit

PROPOSED (CDP plan)
  = same product + three scan types + CDP/nodriver + durable workers
    + coverage ledger + ExactValidation + completeness gate
    + Playwright retired after parity

ACTUAL (today)
  = BEFORE architecture still primary
    + Tag Scan bolted on (real, full verification)
    + scan_type UI/API + ScanRouter bolted on (real routing, legacy execution)
    + Deep Scan label → legacy deep crawl (+ opt-in CDP BFS flags)
    + Page Scan label → PageScanService → legacy orchestrator
    + nodriver cdp_slice + Celery + DB models behind env flags (scaffold)
    − production ledger/gate/EV for Deep/Page / Celery cutover / PW retirement (absent)
```

---

## 6. Documentation Map

| Document | Use when |
|----------|----------|
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Implementing work — numbered gaps (G-xxx) and Steps 1–30 |
| [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md) | Phase backlog and cross-cutting items |
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full story specs, acceptance criteria, test gates |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Verification vocabulary (Tag Scan frozen; Deep/Page TBD Phase 0) |
| This document | As-built vs target architecture; leadership briefings |

**Implementation order:** Start at Step 1 in the gap register. Step 1 (doc hygiene) completed 2026-07-30. **Next: Step 2** (Phase 0 baselines).

---

*Last updated: 2026-07-30 — code-verified against `Acclerator-XDR-Web-App`. For all gaps and step-by-step order see [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md).*

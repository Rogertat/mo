# CDP Scan — Architecture Before / After & Implementation Reality

> **Audience:** Architects, tech leads, product owners  
> **Sources:**  
> - Before: [`Target-Logical-Architecture.md`](../Target-Logical-Architecture.md)  
> - Proposed: [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> - Reality: live code under `Acclerator-XDR-Web-App/` (audited against repo, not the plan’s progress tracker)  
> **Verdict in one line:** Tag Scan (~98%) and Page Scan (~95% code) are production-wired; Deep Scan has substantial CDP/ledger/finish-spine code (~52–78% by phase); durable Celery defaults OFF. **Phase 10 is DONE for audit + interaction capture** under `AUDIT_BROWSER_ENGINE=nodriver` (`cdp_slice`). Overall Phases 0–9 ≈ **77%**; Phase 10 audit/interaction = **100%**.

**Gap checklist & step-by-step plan:** [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md)  
**Pending backlog:** [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md)  
**Last full code audit:** 2026-07-30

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

> **Dedicated before doc:** [`ARCHITECTURE_BEFORE_PLAYWRIGHT.md`](./ARCHITECTURE_BEFORE_PLAYWRIGHT.md)  
> **Dedicated after (proposed) doc:** [`ARCHITECTURE_AFTER_CDP.md`](./ARCHITECTURE_AFTER_CDP.md)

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
| **PARTIAL** | Code exists but incomplete, opt-in only, or not meeting full plan intent |
| **NOT DONE** | Planned module / behaviour absent or experiment-only |

**Completeness %** = story-weighted estimate of plan intent implemented and wired (synced 2026-07-30). Not the same as exit-gate sign-off.

### 3.1 Product & routing

| Item | Status | Completeness | Reality (code evidence) |
|------|--------|--------------|-------------------------|
| Additive `scan_type` on `POST /api/analytics-presence-audit/run` | **DONE** | 100% | Schema + controller accept `page_scan` / `tag_scan` / `deep_scan` |
| `entry_url` alias + url/entry consistency check | **DONE** | 100% | `core/audit/scan_types.py` |
| Frontend scan-type picker + wizard copy | **DONE** | 100% | `components/ui/scan-type-picker.tsx`, `audit-depth-dialog.tsx` |
| Schedule UI sends `scan_type` | **DONE** | 100% | `app/schedule/page.tsx` |
| `ScanRouter` | **DONE** | 90% | Routes all three types; still `run_in_executor` / in-process by default — durable only when Deep durable flag ON |
| Feature-flagged ScanRouter cutover | **DONE** | 100% | `CDP_SCAN_TYPES_ENABLED` (default `true`); Tag always routes |
| `journeys` request field | **DONE** | 90% | Schema + runtime via `journey_executor` on Deep/Page (and durable aggregate) |
| `inventory_seeds` request field | **DONE** | 90% | Consumed on Deep Scan CDP discovery path |

### 3.2 Scan pipelines

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| **Tag Scan** (discover → fetch → parse → XDR map → persist → FE) | **DONE** | 98% | `core/audit/tag_scan/*` + `TagScanService`; FE `tag-scan-summary` |
| Tag Scan ExactValidation | **DONE** | 100% | `tag_scan/exact_validation_adapter.py` |
| Tag Scan CoverageLedger / CompletenessGate | **DONE** | 100% | `tag_scan_ledger.py`, `completeness_gate.py` |
| **Page Scan** as dedicated CDP 5-URL product | **DONE** | 95% | `PageScanService` + `page_scan/cdp_runner.py` CDP-direct; skips BFS; gate + EV; UI/E2E |
| **Deep Scan** as durable CDP rendered-BFS product | **PARTIAL** | 60% | In-process Deep path with CDP BFS default ON (needs nodriver); durable Celery default OFF |
| Deep Scan Redis/Celery page workers | **PARTIAL** | 52% | App/queues/tasks exist; `scan_page_task` real when nodriver; production cutover not default |
| CDP-rendered BFS discovery | **PARTIAL** | 70% | `AUDIT_DEEP_CDP_DISCOVERY` default `true`; still requires `AUDIT_BROWSER_ENGINE=nodriver\|cdp` |

### 3.3 CDP / browser runtime

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Playwright still default production browser | **DONE** *(AS-IS)* | — | `AUDIT_BROWSER_ENGINE` defaults to `playwright` |
| Nodriver pool | **DONE** | 100% | Active when `AUDIT_BROWSER_ENGINE=nodriver` |
| `cdp_slice` interaction runtime | **DONE** | 100% | Audit + interaction capture under nodriver |
| Host-local CDP browser supervisor | **PARTIAL** | 65% | Wired to slice/crawler/journeys/shadow; no proxy/locale pools |
| Shadow comparison harness | **PARTIAL** | 55% | `cdp_shadow_compare.py` + opt-in `CDP_SHADOW_MODE`; ≥20 URL suite missing |
| Network/data-layer collectors | **DONE** | 95% | `cdp_network_collector`, `cdp_data_layer_collector`, `cdp_collector` |
| Phase 10 — audit + interaction PW retirement | **DONE** | **100%** | With `AUDIT_BROWSER_ENGINE=nodriver`, presence audit + interaction capture run nodriver-only (`cdp_slice`) |

### 3.4 Verification spine (plan §9)

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Coverage Ledger + durable rows | **DONE** | 85% | Deep/Page via `CoverageLedger` + `LedgerRepository`; Tag specialized ledger; attempt retention gaps |
| Completeness Gate (Deep/Page/Tag) | **DONE** | 95% | Wired via `runtime_finish` / `RuntimeScanSession` + TagScanService |
| ExactValidation on runtime audit path | **DONE** | 90% | `exact_validation_adapter` on finish path when `project_id > 0` |
| `completeness_status` / `validation_status` / `coverage_summary` | **DONE** | 90% | Stamped into `evidence_summary` on Deep/Page finish |
| Ledger invariants + 5% Deep threshold | **DONE** | 90% | Applied in production gate evaluation |

### 3.5 PoC / Phase 0 foundations

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Pre-Phase-0 nodriver PoC | **PARTIAL** | 40% | `backend/experiments/cdp-arch/` disposable |
| Phase 0 baselines / GO-NO-GO ADR | **PARTIAL** | 55% | Contract + safety + GO ADR exist; measured baseline runs empty; spikes PENDING |
| Persistent scan execution / leases / restart safety | **PARTIAL** | 50% | DB writes for pages/interactions; durable path opt-in; in-process restart still loses work |

### 3.6 Docs honesty check

| Claim | Status |
|-------|--------|
| Plan progress tracker reflects codebase | **ALIGNED** (synced 2026-07-30 full audit) — see `CDP_SCAN_IMPLEMENTATION_PLAN.md` §1 |
| Tag Scan verification TS-0→TS-7 | **DONE** |
| “Deep Scan fully durable CDP product” | **OVERCLAIM** — code substantial, but durable flag default OFF and Playwright default engine |
| “Page Scan is legacy-only façade” | **STALE** — Page Scan is CDP-direct as of 2026-07-30 |
| “Deep/Page gates/EV tests-only” | **STALE** — wired on `runtime_finish` |
| “Product runs on CDP by default” | **SCOPED** — operator env uses nodriver for audit; code default may still be Playwright |

### 3.7 Scaffold inventory (reuse — do not rebuild)

| Module | Path | Wired? | Env / flag |
|--------|------|--------|------------|
| Scan router | `backend/core/audit/scan_router.py` | Yes (in-process) | `CDP_SCAN_TYPES_ENABLED` |
| Page Scan service | `backend/core/audit/page_scan/service.py` | Yes → CDP-direct | — |
| Page Scan CDP runner | `backend/core/audit/page_scan/cdp_runner.py` | Yes | nodriver for full CDP |
| Deep Scan service | `backend/core/audit/deep_scan/service.py` | Yes | CDP BFS default ON + nodriver |
| CDP BFS crawler | `backend/core/audit/deep_scan/cdp_bfs_crawler.py` | Yes (default ON) | `AUDIT_DEEP_CDP_DISCOVERY` + nodriver |
| Inventory reconciler/cache | `deep_scan/inventory_*.py` | Yes (in-process) | — |
| Durable orchestrator / SM / page ledger | `deep_scan/orchestrator.py` etc. | Opt-in | `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` |
| Journey runner/executor | `journey_runner.py`, `journey_executor.py` | Yes | request journeys |
| Celery audit app + tasks | `jobs/audit_celery_app.py`, `audit_tasks.py` | Opt-in | durable flag; `scan_page_task` real when nodriver |
| Execution DB + ledger repo | `models/scan_execution.py`, `coverage/ledger_repository.py` | Yes (pages/interactions) | — |
| Coverage ledger + gates | `coverage/ledger.py`, `completeness_gate.py` | Yes Deep/Page/Tag | — |
| Runtime finish spine | `aggregation/runtime_finish.py` | Yes | aggregator + EV + gate |
| CDP collectors / supervisor / shadow | `browser/cdp_*.py` | Yes (engine-gated) | `AUDIT_BROWSER_ENGINE`, `CDP_SHADOW_MODE` |
| Progress bridge | `realtime/audit_progress_bridge.py` | Opt-in | durable flag |

---

## 4. Phase Scorecard

Against the plan’s Phase 0–10 tracker (code wiring + completeness %, 2026-07-30):

| Phase | Plan intent | Status | Completeness | Notes |
|-------|-------------|--------|--------------|-------|
| Pre-0 PoC | Nodriver feasibility | **PARTIAL** | 40% | experiments + production modules |
| 0 | Baselines, safety, GO/NO-GO | **PARTIAL** | 55% | Docs/ADR yes; measured runs empty |
| 1 | scan_types, ledger, gate, router | **DONE (code)** | 93% | Attempt/retention gaps remain |
| 2 | CDP runtime + shadow compare | **PARTIAL** | 67% | Collectors wired; PW default; shadow suite thin |
| 3 | Rendered BFS discovery | **PARTIAL** | 65% | Default ON + needs nodriver; Redis with durable |
| 4 | Durable Redis/Celery Deep Scan | **PARTIAL** | 52% | Scaffold + real page task; cutover OFF |
| 5 | CDP interaction/journey parity | **PARTIAL** | 78% | Slice + journeys wired under nodriver (capture DONE; full probe port open) |
| 6 | Aggregation + EV + gates | **PARTIAL** | 74% | Finish spine wired; engines bypassed not fed |
| 7 | Deep UI + 50/200/800 acceptance | **PARTIAL** | 78% | UI done; measured SLA open |
| 8 | Page Scan product | **DONE (code)** | 95% | CDP-direct + UI/E2E |
| 9 | Tag Scan | **DONE** | 98% | Full product + verification |
| **10** | **PW retirement — audit + interaction capture** | **DONE** | **100%** | **Completed:** audit + interaction capture on nodriver only. |
| **Phases 0–9** | — | — | **~77%** | — |

---

## 5. Honest Bottom Line

### What you actually have

1. **A real Tag Scan product (~98%)** — container discovery/parse/XDR mapping, API + UI, full verification spine.
2. **A real Page Scan product (~95% code)** — CDP-direct 1–5 URLs, no BFS, gate + ExactValidation, UI/exports/E2E.
3. **A scan-type routing shell** — Deep / Page / Tag via `ScanRouter` + `CDP_SCAN_TYPES_ENABLED`.
4. **Substantial Deep Scan CDP/ledger code** — BFS (default ON), coverage ledger, finish spine (aggregator/EV/gate), journeys, UI — **durable Celery defaults OFF**.
5. **Phase 10 (audit + interactions) — DONE (100%)** — with `AUDIT_BROWSER_ENGINE=nodriver`, audits and interaction capture no longer use Playwright on that path.
6. **Opt-in durable path** — Celery queues, progress bridge, real `scan_page_task` when nodriver — not production default.

### What leadership should not believe

- That Deep Scan is already the planned **default durable** CDP rendered-BFS product. Durable flag is OFF.
- That Phase 0/7 measured SLAs are proven. Baseline/50/200/800 runs are empty or synthetic only.
- That classic Launch/GTM/AEP engines are fed CDP evidence (E6-S3). When nodriver is on, `cdp_slice` **replaces** them.

### Architecture relationship (simple)

```text
BEFORE (Target Logical Architecture)
  = one lifecycle × platform plugins × Playwright audit

PROPOSED (CDP plan)
  = same product + three scan types + CDP/nodriver + durable workers
    + coverage ledger + ExactValidation + completeness gate
    + Playwright retired after parity

ACTUAL (2026-07-30)
  = Tag Scan complete (~98%)
    + Page Scan CDP-direct complete (~95% code)
    + Deep Scan substantial (~52–78% by phase) behind flags
    + verification spine wired for Deep/Page finish
    + Phase 10 DONE for audit + interaction capture (nodriver-only)
    + durable Celery Deep Scan opt-in (default OFF)
    − measured baselines / default durable cutover
```

---

## 6. Documentation Map

| Document | Use when |
|----------|----------|
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Implementing work — numbered gaps (G-xxx) and Steps 1–30 |
| [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md) | Phase backlog and cross-cutting items |
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full story specs, acceptance criteria, test gates |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Verification vocabulary (Tag Scan frozen; Deep/Page in v2 contract) |
| [`ARCHITECTURE_BEFORE_PLAYWRIGHT.md`](./ARCHITECTURE_BEFORE_PLAYWRIGHT.md) | Playwright-era architecture only (before) |
| [`ARCHITECTURE_AFTER_CDP.md`](./ARCHITECTURE_AFTER_CDP.md) | Proposed CDP/nodriver architecture only (after) |
| This document | As-built vs target architecture; leadership briefings |

**Implementation order:** Prefer measured Phase 0 baselines and durable Deep cutover proof next. See gap register for remaining OPEN items.

---

*Last updated: 2026-07-30 — completeness % for Phases 0–9 ≈ 77%; Phase 10 audit + interaction capture = 100% (nodriver). For gaps see [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md).*

# CDP Scan — Architecture Before / After & Implementation Reality

> **Audience:** Architects, tech leads, product owners  
> **Sources:**  
> - Before: [`Target-Logical-Architecture.md`](../Target-Logical-Architecture.md)  
> - Proposed: [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> - Reality: live code under `Acclerator-XDR-Web-App/` (audited against repo, not the plan’s progress tracker)  
> **Verdict in one line:** Tag Scan + scan-type UI are real; Deep/Page are mostly a façade over the old Playwright crawl; the CDP durability/verification spine is largely missing.

---

## Table of Contents

1. [Architecture Before CDP](#1-architecture-before-cdp)
2. [Proposed Architecture With CDP](#2-proposed-architecture-with-cdp)
3. [Implementation Status Grid](#3-implementation-status-grid)
4. [Phase Scorecard](#4-phase-scorecard)
5. [Honest Bottom Line](#5-honest-bottom-line)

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
| `ScanRouter` | **PARTIAL** | Routes `tag_scan` + `deep_scan` only; `page_scan` falls through to legacy; still `run_in_executor` / threads — **not** durable |
| Feature-flagged ScanRouter cutover | **NOT DONE** | Explicit tag/deep route without plan’s feature-flag gate |
| `journeys` / `inventory_seeds` request fields | **NOT DONE** | On schema; **zero consumers** in scan services |

### 3.2 Scan pipelines

| Item | Status | Reality |
|------|--------|---------|
| **Tag Scan** (discover → fetch → parse → XDR map → persist → FE) | **DONE** | `core/audit/tag_scan/*` + `TagScanService` via `ScanRouter`; FE `tag-scan-results.ts` |
| Tag Scan ExactValidation | **DONE** | `core/audit/tag_scan/exact_validation_adapter.py`; `TagScanService` sets `validation_status`, `exact_validation_run`, `exact_validation_pass` |
| Tag Scan unified CoverageLedger / CompletenessGate | **DONE** | `core/audit/coverage/tag_scan_ledger.py`, `completeness_gate.py` |
| **Page Scan** as dedicated CDP 5-URL product | **NOT DONE** | Contract validates 1–5 URLs; **no** `PageScanService`; executes **legacy** `AuditOrchestrator` |
| **Deep Scan** as durable CDP rendered-BFS product | **NOT DONE** | `DeepScanService` is a thin wrapper: `create_comprehensive_audit(..., audit_depth="all")` + stamp `scan_type` |
| Deep Scan Redis/Celery page workers | **NOT DONE** | No `audit_celery_app`; audits still API-process / in-memory jobs |
| CDP-rendered BFS discovery (production) | **NOT DONE** | Prod still uses `core/audit/crawler.py` (sitemap/HTTP/static); BFS lives under `experiments/cdp-arch` only |

### 3.3 CDP / browser runtime

| Item | Status | Reality |
|------|--------|---------|
| Playwright still default production browser | **DONE** *(as AS-IS fact)* | `AUDIT_BROWSER_ENGINE` defaults to `playwright` |
| Nodriver pool | **PARTIAL** | `core/browser/nodriver_pool.py` — opt-in only |
| `cdp_slice` interaction runtime (67-key catalogs) | **PARTIAL** | Real code; wired when `AUDIT_BROWSER_ENGINE=nodriver`; replaces PW engines for that run — **not** plan’s full page executor + ledger + EV |
| Host-local CDP browser supervisor (Celery worker topology) | **NOT DONE** | Plan’s per-worker supervisor model not built |
| Shadow comparison harness (PW vs CDP parity) | **NOT DONE** | No production `cdp_shadow_compare`; PoC compare not cutover evidence |
| Backend Playwright retirement (Phase 10) | **NOT DONE** | PW remains primary across audit/heal/proof paths |

### 3.4 Verification spine (plan §9)

| Item | Status | Reality |
|------|--------|---------|
| Coverage Ledger service + durable rows | **PARTIAL** | Tag Scan ledger in-memory + persisted snapshot; no shared DB execution tables |
| Completeness Gate (Deep/Page/Tag shared rules) | **PARTIAL** | Tag Scan gate in `completeness_gate.py`; Deep/Page not wired |
| ExactValidation on runtime audit path | **NOT DONE** | Still XRapper/validate-centric |
| `completeness_status` / `validation_status` / rich `coverage_summary` on Deep/Page | **NOT DONE** | Tag stamps some coverage fields; Deep stamps `scan_type` over legacy results |
| Ledger invariants + gate thresholds (5% partial, etc.) | **NOT DONE** | Not implemented |

### 3.5 PoC / Phase 0 foundations

| Item | Status | Reality |
|------|--------|---------|
| Pre-Phase-0 nodriver PoC | **PARTIAL** | `backend/experiments/cdp-arch/` — disposable; **not** imported by production audit |
| Phase 0 baselines / workload profiles / GO-NO-GO ADR | **NOT DONE** | No approved benchmark package meeting plan exit gate |
| Persistent scan execution state / leases / restart safety | **NOT DONE** | Restart still loses in-process audit work |

### 3.6 Docs honesty check

| Claim | Status |
|-------|--------|
| Plan progress tracker: all phases `NOT STARTED` | **MISALIGNED** — understates Tag Scan, scan UI, `scan_types`, opt-in `cdp_slice` |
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

---

## 4. Phase Scorecard

Against the plan’s Phase 0–10 tracker, using **code wiring** (not the stale table in the plan doc):

| Phase | Plan intent | Score | Notes |
|-------|-------------|-------|-------|
| Pre-0 PoC | Nodriver feasibility | **PARTIAL** | Experiment folder only |
| 0 | Baselines, safety, GO/NO-GO | **NOT DONE** | |
| 1 | scan_types, ledger, gate, execution DB, router | **PARTIAL** | Types + router + Tag path; ledger/gate/DB **missing** |
| 2 | CDP runtime + shadow compare | **PARTIAL** | Opt-in `cdp_slice`; shadow **missing** |
| 3 | Rendered BFS discovery | **NOT DONE** | |
| 4 | Durable Redis/Celery Deep Scan | **NOT DONE** | |
| 5 | CDP interaction/journey parity | **NOT DONE** | Opt-in slice ≠ this phase |
| 6 | Aggregation + ExactValidation + gates | **NOT DONE** | |
| 7 | Deep UI + 50/200/800 acceptance | **NOT DONE** | FE labels only |
| 8 | Page Scan product | **NOT DONE** | Contract/UI only; legacy backend |
| 9 | Tag Scan | **DONE** *(early)* | Real pipeline; EV/ledger still weak vs plan |
| 10 | Playwright removal | **NOT DONE** | |

---

## 5. Honest Bottom Line

### What you actually have

1. **A real Tag Scan product** — container discovery/parse/XDR mapping, API + UI. Closest thing to “CDP plan shipped.”
2. **A scan-type façade** — users pick Deep / Page / Tag; Deep and Page largely run the **old Playwright + crawl** architecture with a `scan_type` stamp.
3. **An opt-in nodriver interaction slice** — useful engineering, not a completed CDP platform migration.
4. **Almost none of the verification/durability spine** — no CoverageLedger, no CompletenessGate, no audit Celery, no ExactValidation-on-audit, no shadow parity, no Playwright retirement.

### What leadership should not believe

- That Deep Scan is the planned durable CDP rendered-BFS product. **It is not.**  
  Evidence: `backend/core/audit/deep_scan/service.py` → `create_comprehensive_audit(..., audit_depth="all")`.
- That Page Scan is a dedicated five-URL CDP package. **It is not.**  
  Evidence: `uses_scan_router` excludes `page_scan`; no page-scan service.
- That the product “runs on CDP now.” **Default path is still Playwright.**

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
    + Tag Scan bolted on (real)
    + scan_type UI/API bolted on (real)
    + Deep Scan label → legacy deep crawl (façade)
    + Page Scan label → legacy orchestrator (façade)
    + nodriver cdp_slice behind env flag (optional alternate)
    − ledger / gate / Celery audit / EV-on-audit / PW retirement (absent)
```

---

*Generated from repo inspection of `Acclerator-XDR-Web-App` against `Target-Logical-Architecture.md` and `CDP_SCAN_IMPLEMENTATION_PLAN.md`. Prefer this document over the plan’s Phase status table when asking “what is implemented.”*

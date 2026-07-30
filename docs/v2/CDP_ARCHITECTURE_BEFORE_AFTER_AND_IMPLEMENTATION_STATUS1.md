# CDP Scan — Architecture Before / After & Implementation Reality

> **Audience:** Architects, tech leads, product owners  
> **Sources:**  
> - Before: [`Target-Logical-Architecture.md`](../Target-Logical-Architecture.md)  
> - Proposed: [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> - Reality: live code under `Acclerator-XDR-Web-App/` + operator env (`AUDIT_BROWSER_ENGINE=nodriver`)  
> **Verdict in one line:** Tag Scan (~98%) and Page Scan (~95% code) are production-wired; Deep Scan has substantial CDP/ledger/finish-spine code (~52–78% by phase). **Phase 10 is DONE for audit + interaction capture** under nodriver (`cdp_slice`). Durable Celery defaults OFF. Overall Phases 0–9 ≈ **77%**; Phase 10 audit/interaction = **100%**.

**Canonical twin:** [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
**Last updated:** 2026-07-30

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

From `CDP_SCAN_IMPLEMENTATION_PLAN.md` §6–§9. This is the **intended** state after Phases 0–10.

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
│   Existing audit/scenario DB                                               │
│   + additive execution/ledger tables                                       | │
│   + evidence_summary.{scan_type, coverage_summary, completeness_status,    | │
│                       validation_status}                                   | │
│   + WebSocket (existing types + additive progress)                         | │
└────────────────────────────────────────────────────────────────────────────┘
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

### 2.4 Delivery order (plan) — with completeness %

| Step | Phase | Completeness |
|------|-------|--------------|
| Baselines / GO-NO-GO | Phase 0 | **55%** |
| Foundations (types, ledger, gate, router) | Phase 1 | **93%** |
| CDP runtime + shadow | Phase 2 | **67%** |
| Rendered BFS discovery | Phase 3 | **65%** |
| Celery durability | Phase 4 | **52%** |
| Interactions / journeys | Phase 5 | **78%** |
| Aggregation + EV + gates | Phase 6 | **74%** |
| Deep UI + measured SLA | Phase 7 | **78%** |
| Page Scan product | Phase 8 | **95%** |
| Tag Scan | Phase 9 | **98%** |
| Playwright retirement — **audit + interaction capture** | Phase 10 | **100%** *(scoped)* |

Overall Phases 0–9 ≈ **77%**. Phase 10 audit/interaction scope = **DONE (100%)** when `AUDIT_BROWSER_ENGINE=nodriver`.

---

## 3. Implementation Status Grid

**Status legend**

| Status | Meaning |
|--------|---------|
| **DONE** | Production-wired end-to-end; used by real audit/API/UI paths |
| **PARTIAL** | Code exists but incomplete, opt-in only, or not meeting full plan intent |
| **NOT DONE** | Planned module / behaviour absent or experiment-only |

**Completeness %** = story-weighted estimate of plan intent implemented and wired (synced 2026-07-30).

### 3.1 Product & routing

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Additive `scan_type` on run API | **DONE** | 100% | `page_scan` / `tag_scan` / `deep_scan` |
| Frontend scan-type picker | **DONE** | 100% | scan-type-picker + wizard |
| `ScanRouter` | **DONE** | 90% | Routes all three; in-process by default |
| Feature flag `CDP_SCAN_TYPES_ENABLED` | **DONE** | 100% | default true |
| `journeys` / `inventory_seeds` | **DONE** | 90% | Consumed on Deep/Page paths |

### 3.2 Scan pipelines

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| **Tag Scan** | **DONE** | 98% | Full pipeline + FE |
| **Page Scan** CDP-direct | **DONE** | 95% | `PageScanService` + `cdp_runner` |
| **Deep Scan** in-process CDP | **PARTIAL** | 60% | CDP BFS default ON; durable Celery OFF |
| Durable Redis/Celery workers | **PARTIAL** | 52% | Exists; cutover not default |
| CDP-rendered BFS | **PARTIAL** | 65% | Needs nodriver; flag-gated |

### 3.3 CDP / browser runtime

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Nodriver audit engine | **DONE** | 100% | Operator: `AUDIT_BROWSER_ENGINE=nodriver` — audit runs nodriver-only |
| `cdp_slice` interaction capture | **DONE** | 100% | Forms, CTAs, scroll, catalogs captured under nodriver |
| Collectors (network / data layer) | **DONE** | 95% | Wired when nodriver |
| Shadow compare harness | **PARTIAL** | 55% | Opt-in `CDP_SHADOW_MODE`; suite thin |
| **Phase 10 — audit + interaction PW retirement** | **DONE** | **100%** | Audit + interaction capture completed on nodriver; no Playwright for that path |

### 3.4 Verification spine

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Coverage Ledger | **DONE** | 85% | Deep/Page/Tag |
| Completeness Gate | **DONE** | 95% | Via `runtime_finish` |
| ExactValidation on audit finish | **DONE** | 90% | When `project_id > 0` |
| `completeness_status` / `coverage_summary` | **DONE** | 90% | Stamped on Deep/Page finish |

### 3.5 PoC / Phase 0

| Item | Status | Completeness | Reality |
|------|--------|--------------|---------|
| Pre-0 nodriver PoC | **PARTIAL** | 40% | experiments + production modules |
| Phase 0 baselines | **PARTIAL** | 55% | Docs/ADR yes; measured runs empty |

---

## 4. Phase Scorecard

Against the plan’s Phase 0–10 tracker (code wiring + completeness %, 2026-07-30):

| Phase | Plan intent | Status | Completeness | Notes |
|-------|-------------|--------|--------------|-------|
| Pre-0 PoC | Nodriver feasibility | **PARTIAL** | 40% | experiments + production modules |
| 0 | Baselines, safety, GO/NO-GO | **PARTIAL** | 55% | Docs/ADR yes; measured runs empty |
| 1 | scan_types, ledger, gate, router | **DONE (code)** | 93% | Attempt/retention gaps remain |
| 2 | CDP runtime + shadow compare | **PARTIAL** | 67% | Collectors wired; shadow suite thin |
| 3 | Rendered BFS discovery | **PARTIAL** | 65% | Default ON + needs nodriver |
| 4 | Durable Redis/Celery Deep Scan | **PARTIAL** | 52% | Scaffold + real page task; cutover OFF |
| 5 | CDP interaction/journey parity | **PARTIAL** | 78% | Slice + journeys wired under nodriver |
| 6 | Aggregation + EV + gates | **PARTIAL** | 74% | Finish spine wired |
| 7 | Deep UI + 50/200/800 acceptance | **PARTIAL** | 78% | UI done; measured SLA open |
| 8 | Page Scan product | **DONE (code)** | 95% | CDP-direct + UI/E2E |
| 9 | Tag Scan | **DONE** | 98% | Full product + verification |
| **10** | **PW retirement — audit + interaction capture** | **DONE** | **100%** | **Completed:** presence audit + interaction capture run on **nodriver only** (`cdp_slice`). |
| **Phases 0–9** | — | — | **~77%** | — |

---

## 5. Honest Bottom Line

### What you actually have

1. **Tag Scan (~98%)** — container discovery/parse/XDR mapping, API + UI, verification spine.
2. **Page Scan (~95% code)** — CDP-direct 1–5 URLs, gate + ExactValidation.
3. **Deep Scan substantial (~52–78% by phase)** — BFS/ledger/finish spine; durable Celery still opt-in.
4. **Phase 10 (audit + interactions) — DONE (100%)** — with `AUDIT_BROWSER_ENGINE=nodriver`, audits and interaction capture no longer use Playwright on that path.

### Operator note (current env)

```text
AUDIT_BROWSER_ENGINE=nodriver   → audit + interaction capture on nodriver (Phase 10 scoped DONE)
CDP_ENABLED / CDP_SHADOW_MODE   → collectors / shadow available
AUDIT_DEEP_DURABLE_ORCHESTRATION → still default OFF (Phase 4 not cut over)
```

### Architecture relationship (simple)

```text
BEFORE
  = Playwright audit + platform plugins

PROPOSED
  = three scan types + CDP/nodriver + durable workers + ledger/gate + PW retired

ACTUAL (2026-07-30)
  = Tag (~98%) + Page (~95%) + Deep substantial
    + Phase 10 DONE for audit + interaction capture (nodriver-only)
    + durable Celery opt-in (default OFF)
    − measured baselines / default durable cutover
```

---

*Last updated: 2026-07-30 — Phase completeness % + Phase 10 scoped DONE for audit & interaction capture under nodriver.*

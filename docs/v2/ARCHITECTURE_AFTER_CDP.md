# Architecture After — Proposed CDP / Nodriver Scan

> **Audience:** Architects, tech leads, product owners  
> **Scope:** **Intended** presence-scan architecture after CDP rearchitecture (Phases 0–10)  
> **Companion (before):** [`ARCHITECTURE_BEFORE_PLAYWRIGHT.md`](./ARCHITECTURE_BEFORE_PLAYWRIGHT.md)  
> **Status brief (what actually shipped):** [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
> **Sources:** `CDP_SCAN_IMPLEMENTATION_PLAN.md` §6–§9, `cdp-architecture-decision-record.md`

> **Important:** This document describes the **proposed / target** architecture. It is **not** a claim that every piece is production-default today. See the status brief for as-built reality (Playwright still default engine; durable Celery default OFF).

---

## 1. One-line summary

Same product lifecycle + **three scan types** (Tag / Page / Deep) + **CDP via nodriver** + durable Redis/Celery page workers + **coverage ledger + ExactValidation + completeness gate** — backend Playwright retired after parity (Phase 10).

---

## 2. Design principles (after)

| Principle | How it shows up |
|-----------|-----------------|
| Outcome-oriented scans | Explicit `scan_type`: `tag_scan` \| `page_scan` \| `deep_scan` |
| CDP production browser | Nodriver → Chromium DevTools Protocol (not Playwright in backend prod) |
| Rendered discovery | Deep Scan uses **CDP-rendered BFS** (SPA-aware) |
| Durable Deep orchestration | Redis queues + Celery page workers (restart-safe) |
| Shared page executor | Page Scan reuses Deep’s CDP page executor (no second engine) |
| Verification spine | Coverage Ledger → ExactValidation → Completeness Gate |
| Frontend Playwright | Remains **E2E test runner only** |

---

## 3. Component architecture (proposed CDP)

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
```

---

## 4. Browser ownership (proposed Deep / Page workers)

```text
API process (FastAPI)
     │
     ▼
ScanRouter (scan_type)
     │
     ▼
Celery (Redis)
     ├─ audit-orchestrator
     ├─ audit-discovery   ← CDP rendered BFS
     ├─ audit-page        ← one active page task per worker
     └─ audit-aggregate   ← ledger merge + EV + gate
            │
            ▼
N page-worker processes
     └── one asyncio loop
            └── one CDP supervisor (nodriver)
                   └── one Chromium
                          └── isolated tab/context per page
                                 (no shared Python browser objects across workers)
```

**Rules:**

- Celery workers must **not** share Python browser objects.
- Prefer `prefork` / dedicated page-worker process — **not** gevent/eventlet for nodriver.
- Scale by adding measured page-worker processes; browser launch count ≤ active page workers.
- Frontend Playwright stays test-only; backend production target is CDP/nodriver.

---

## 5. Why Redis and Celery

Deep Scan can run for **tens of minutes across hundreds of pages**. That work cannot live inside the FastAPI process the way the Playwright-era audit did. Redis and Celery exist to make Deep Scan **durable, scalable, and restart-safe**.

### Problem with in-process jobs (before)

| Issue | What happened without Redis/Celery |
|-------|-------------------------------------|
| API owns the job | Deploy, crash, or restart of the API **kills** an in-flight Deep Scan |
| Single process | Browser CPU/RAM competes with HTTP/WebSocket traffic |
| No page queue | Cannot fan out “one page = one unit of work” across workers |
| Lost progress | Mid-scan state lived in memory — no reliable resume |
| Weak completeness | Hard to prove every discovered URL was attempted after a failure |

### What each piece does

```text
Redis
  ├── durable task queues (orchestrator / discovery / page / aggregate)
  ├── page work frontier (discovered URLs waiting to be processed)
  ├── leases / visibility timeouts (reclaim stuck page tasks)
  └── progress keys (bridge → WebSocket; reconnect / poll fallback)

Celery
  ├── runs tasks outside the API process
  ├── discovery, page, and aggregate stages as separate jobs
  ├── scales by adding page-worker processes (not by growing the API box)
  └── retries / late-ack so a failed worker does not silently drop a page
```

### Why this pairing (not “just threads in FastAPI”)

| Goal | How Redis + Celery deliver it |
|------|-------------------------------|
| **Restart safety** | Queue + DB hold work; API restart does not erase the scan |
| **Horizontal scale** | Add page workers for 50 → 200 → 800 page classes |
| **Isolation** | Each page worker owns one CDP Chromium — no shared browser objects with the API |
| **Fair progress** | Prefetch=1, late ack, visibility timeout → stuck pages are reclaimed |
| **Honest completeness** | Orchestrator can wait until the queue drains, then run aggregate + Completeness Gate |
| **Outage behaviour** | Scans pause; DB keeps terminal/partial state — no silent data loss |

### Scope note

- **Deep Scan** is the primary consumer of Redis + Celery (site-wide BFS + page fan-out).
- **Page Scan** (1–5 URLs) may stay sequential in-process for simplicity, but reuses the **same CDP page executor**.
- **Tag Scan** does not need a page queue; it is artifact fetch/parse, not multi-page browser fan-out.

In short: **Redis is the durable backlog and progress bus; Celery is the out-of-process worker runtime.** Together they replace “API thread runs the whole audit” so enterprise Deep Scans can survive restarts and scale by page count.

---

## 6. Verification spine (proposed)

```text
Evidence collection (CDP network / data layer / interactions / containers)
        │
        v
Coverage Ledger
   discovered → eligible → attempted → executed → observed → skipped → failed
        │
        v
ExactValidationService   (runtime or container evidence vs XDR)
        │
        v
Existing audit logics / aggregation
        │
        v
Completeness Gate   → complete | partial | failed
        │
        v
Persist + WebSocket + UI + export
```

---

## 7. Scan products (proposed)

| Scan type | Intent | Browser |
|-----------|--------|---------|
| **Deep Scan** | Full declared inventory via CDP-rendered BFS + durable page queue + ledger/gate | CDP required |
| **Page Scan** | 1–5 URLs, same CDP page executor, **no** site-wide BFS | CDP required |
| **Tag Scan** | Public container artifact assessment vs XDR — not per-page runtime proof | Minimal / optional discovery only |

```text
Tag Scan  → config/artifact proof (fast)
Page Scan → scoped runtime proof (1–5 URLs)
Deep Scan → site-wide runtime proof (BFS + queue)
```

---

## 8. Playwright vs CDP — side-by-side

| Concern | Before (Playwright) | After (proposed CDP) |
|---------|---------------------|----------------------|
| Browser engine | Playwright Chromium pool | Nodriver → CDP Chromium |
| Discovery | Sitemap + HTTP/static HTML BFS | CDP-rendered BFS (Deep) |
| Scan products | `audit_depth` only | Tag / Page / Deep |
| Job ownership | API process / in-memory | Redis + Celery (Deep target) |
| Page isolation | Shared pool contexts | Isolated context/tab per page task |
| Completeness | Finish when loop ends | Completeness Gate + ledger |
| ExactValidation | Separate path | Wired into finish spine |
| Backend Playwright | Production default | Retired after Phase 10 sign-off |
| Frontend Playwright | E2E tests | E2E tests (unchanged) |

---

## 9. End-to-end Deep Scan path (proposed)

```text
POST /api/analytics-presence-audit/run  { scan_type: "deep_scan", … }
     │
     ▼
ScanRouter
     │
     ▼
Durable Deep orchestrator
     │
     ├─► Discovery task
     │      CDP-rendered BFS + inventory seeds
     │      → page work queue (Redis)
     │
     ├─► Page workers (N)
     │      CDP supervisor → visit / interact / collect beacons
     │      → ledger rows + evidence
     │
     └─► Aggregate task
            Coverage Ledger merge
            ExactValidation
            Completeness Gate
            Persist evidence_summary + WebSocket
```

---

## 10. Delivery order (plan)

```text
Phase 0  Foundations / baselines / GO-NO-GO ADR
Phase 1  scan_types, ledger, gate, router
Phase 2  CDP runtime + shadow compare
Phase 3  Rendered BFS discovery
Phase 4  Durable Redis/Celery Deep Scan
Phase 5  CDP interaction / journey parity
Phase 6  Aggregation + EV + gates
Phase 7  Deep UI + acceptance (50 / 200 / 800)
Phase 8  Page Scan product
Phase 9  Tag Scan product
Phase 10 Backend Playwright retirement
```

*(Code reality diverged — Tag/Page shipped earlier; Deep durability and default CDP cutover lag. See status brief.)*

---

## 11. Key proposed modules

| Area | Path |
|------|------|
| Scan router | `backend/core/audit/scan_router.py` |
| Deep Scan | `backend/core/audit/deep_scan/` |
| Page Scan | `backend/core/audit/page_scan/` |
| Tag Scan | `backend/core/audit/tag_scan/` |
| CDP browser | `backend/core/browser/cdp_*.py`, `nodriver_pool.py` |
| Coverage / gate | `backend/core/audit/coverage/` |
| Finish spine | `backend/core/audit/aggregation/runtime_finish.py` |
| Celery audit | `backend/jobs/audit_celery_app.py`, `audit_tasks.py` |
| Execution models | `backend/models/scan_execution.py` |

---

## 12. Previous document

See **[`ARCHITECTURE_BEFORE_PLAYWRIGHT.md`](./ARCHITECTURE_BEFORE_PLAYWRIGHT.md)** for the Playwright-era architecture this design replaces.

For **what is implemented vs still flagged**, use [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md).

---

*Last updated: 2026-07-30 — proposed target architecture from CDP plan + ADR*

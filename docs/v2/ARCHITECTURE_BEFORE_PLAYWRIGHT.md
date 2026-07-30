# Architecture Before — Playwright-Based Audit

> **Audience:** Architects, tech leads, product owners  
> **Scope:** Presence audit / scan path **before** the CDP rearchitecture  
> **Companion (proposed after):** [`ARCHITECTURE_AFTER_CDP.md`](./ARCHITECTURE_AFTER_CDP.md)  
> **Status brief:** [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
> **Sources:** `Target-Logical-Architecture.md`, live `core/browser/pool.py`, `core/audit/crawler.py`, `AuditOrchestrator`

---

## 1. One-line summary

One product lifecycle × platform plugins (Launch / GTM / AEP) × **Playwright Chromium pool** inside the API process — no scan-type products, no durable page queue, no coverage completeness gate.

---

## 2. Design principles (before)

| Principle | How it showed up |
|-----------|------------------|
| Platform plugins | `PlatformRegistry` + `core/platform/{launch,gtm,aep_websdk}/` |
| Browser automation | Playwright Chromium via `core/browser/pool.py` |
| Discovery | Sitemap seeds + HTTP/static-HTML BFS (`core/audit/crawler.py`) — **not** JS-rendered SPA crawl |
| Job ownership | In-process / `run_in_executor` — restart loses work |
| Realtime | In-process WebSocket manager |
| Depth control | UI `audit_depth` (single / 10 / 25 / 50 / 100 / all) — **not** Tag / Page / Deep products |
| Validation | `ExactValidationService` existed on a separate path — **not** wired into presence finish |

---

## 3. Component architecture (Playwright era)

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
│  heal/ │ proof/ │ rollback/ │ deploy/ │ validate/ (XRapper, separate)        │
│  governance/ │ browser/ (Playwright pool) │ jobs/ (in-memory) │ realtime/    │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         ▼                          ▼                          ▼
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────────────┐
│  models/        │      │  db/engine      │      │  EXTERNAL                │
│  SQLModel DTOs  │      │  MySQL/SQLite   │      │  Adobe │ GTM │ AEP       │
└─────────────────┘      └─────────────────┘      │  Playwright Chromium     │
                                                   └─────────────────────────┘
```

---

## 4. Audit execution path (before)

```text
POST /api/analytics-presence-audit/run
     │
     ▼
base_controller
     │  thread / run_in_executor  (API process owns the job)
     ▼
AuditOrchestrator
     │
     ├─► crawler.py
     │      sitemap seeds
     │      + HTTP / static-HTML BFS
     │      (SPA routes often missed)
     │
     ├─► Playwright pool (core/browser/pool.py)
     │      acquire context → visit URL
     │      DOM + network + JS globals
     │      interaction probes (CTA, form, scroll, …)
     │
     ├─► engines / platform plugins
     │      launch | gtm | aep_websdk
     │
     └─► persist scenarios + in-process WebSocket progress
```

### Browser ownership (before)

```text
API process
   └── Playwright Chromium pool
          └── shared contexts / batched URL visits
                 (same process as FastAPI — not restart-safe)
```

---

## 5. What Playwright did well

| Strength | Detail |
|----------|--------|
| Mature automation API | Pages, frames, network, screenshots, input |
| Existing pool | Reused across presence audit and related paths |
| Platform engines | Launch / GTM / AEP logics already coded against PW evidence |
| Interaction probes | CTA, form, scroll engines lived on Playwright |

---

## 6. Known gaps (why CDP was proposed)

```text
┌──────────────────────────────────────────────────────────────────────┐
│  Gap                              │  Impact                          │
├───────────────────────────────────┼──────────────────────────────────┤
│  API process owns the job         │  Restart = lost / partial work   │
│  No scan_type router              │  No Tag / Page / Deep products   │
│  Static / HTTP BFS discovery      │  Weak on JS-rendered SPAs        │
│  No durable per-page queue        │  Cannot scale 200–800 pages      │
│  No coverage ledger / gate        │  Finish ≠ full inventory proof   │
│  ExactValidation disconnected     │  Presence ≠ XDR exact match      │
│  UI depth ≠ outcome products      │  Users pick counts, not intents  │
│  PW pool in API process           │  Memory/CPU contention with API  │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 7. Concern comparison snapshot

| Concern | Before (Playwright) |
|---------|---------------------|
| Browser engine | Playwright Chromium |
| Discovery | Sitemap + HTTP/static HTML BFS |
| Scan products | None (`audit_depth` only) |
| Orchestration | In-process / in-memory jobs |
| Completeness proof | None |
| ExactValidation on audit finish | No |
| Production retirement target | N/A — this **is** the production path |

---

## 8. Related modules (before baseline)

| Area | Path |
|------|------|
| Audit orchestrator | `backend/core/audit/` (classic path) |
| Crawler | `backend/core/audit/crawler.py` |
| Playwright pool | `backend/core/browser/pool.py` |
| Audit browser helper | `backend/core/browser/audit_browser.py` |
| Platform plugins | `backend/core/platform/{launch,gtm,aep_websdk}/` |
| Jobs | `backend/core/jobs/` (in-memory) |
| Realtime | `backend/core/realtime/` |

---

## 9. Next document

See **[`ARCHITECTURE_AFTER_CDP.md`](./ARCHITECTURE_AFTER_CDP.md)** for the proposed CDP/nodriver architecture (scan types, durable workers, ledger, gate, Playwright retirement).

---

*Last updated: 2026-07-30*

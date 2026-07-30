# CDP Scan Implementation Plan — Codebase Audit Report

> **Plan audited:** [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
> **Codebase:** `Acclerator-XDR-Web-App`  
> **Audit date:** 2026-07-30 (updated after gap close-out)  
> **Method:** Story-by-story check + implementation of closable remaining gaps

---

## 1. Honest score (do not confuse these two)

| Score type | Result | Meaning |
|------------|--------|---------|
| **Code / story implementation** | **~93%** | Modules, flags, tests, UI, and prep for Phases 0–10 exist and match plan intent |
| **Plan exit-gate / production proof** | **~78%** | Measured baselines, durable soak, 50/200/800 SLA, and Playwright retirement are **not** fully closed |

**You cannot truthfully claim 100% exit-gate success** until:

1. Phase 0 baselines have real measured runs (not empty/`pending_capture`).
2. Phase 7 50/200/800 JSON files contain measured runs (not `synthetic_fixture`).
3. Phase 4 durable orchestration is proven under kill/resume in a real Redis/Celery env (default is still OFF).
4. Phase 10 removes backend Playwright after canary soak and sign-off (still Playwright-default today).

Gap close-out in this session raised **code completeness** substantially. It did **not** invent fake SLA numbers or delete Playwright.

---

## 2. Executive verdict (after gap close-out)

| Area | Status |
|------|--------|
| Phase 1 contracts / ledger / gate / router | **DONE (code)** + retention cleanup |
| Phase 2 CDP runtime | **DONE (code)** + version logging + expanded shadow fixtures |
| Phase 3 discovery | **DONE (code)** + locale/pagination policy + fixture site |
| Phase 4 durable orch | **PARTIAL** — DLQ + tasks exist; durable default **OFF** |
| Phase 5 interactions | **DONE (code)** — open-shadow/frame discovery + safety/journeys |
| Phase 6 aggregation | **DONE (code)** — non-terminal mandatory work cannot be `complete`; EV skipped with reason |
| Phase 7 UI | **DONE (code)**; SLA measurement **still open** |
| Phase 8 Page Scan | **DONE (code)** — bounded concurrency ≤5 |
| Phase 9 Tag Scan | **DONE (code)** + E2E stub |
| Phase 10 retirement | **PREP only** — canary percent default 0 + cutover checklist |

### Defaults (unchanged for safety)

| Flag | Default |
|------|---------|
| `AUDIT_BROWSER_ENGINE` | `playwright` |
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | `false` |
| `CDP_BROWSER_CANARY_PERCENT` | `0` |
| `AUDIT_DEEP_CDP_DISCOVERY` | `true` (effective only when nodriver/cdp engine on) |

---

## 3. Phase scorecard

| Phase | Code status | Exit gate met? | Approx code % | Approx exit-gate % |
|-------|-------------|----------------|---------------|--------------------|
| **0** | Contracts/ADR/scripts done; baselines empty | **No** | 85% | 50% |
| **1** | Done + retention | **Yes** | 98% | 95% |
| **2** | Done + shadow fixtures | **Mostly** | 95% | 85% |
| **3** | Done + fixture site | **Mostly** (needs nodriver live) | 95% | 85% |
| **4** | Scaffold + DLQ | **No** (default OFF) | 80% | 55% |
| **5** | Done (code) | **Mostly** (live parity pending) | 92% | 80% |
| **6** | Done (code) | **Yes** for finish spine | 95% | 90% |
| **7** | UI/cache done | **No** (SLA synthetic) | 90% | 65% |
| **8** | Done | **Yes** | 98% | 95% |
| **9** | Done | **Yes** | 97% | 95% |
| **10** | Prep only | **No** | 25% | 10% |
| **Overall** | — | — | **~93%** | **~78%** |

---

## 4. What was closed in the gap push (this session)

### Phase 1–4 / 8
- Scan ledger TTL cleanup (`cleanup_scan_execution_older_than`, retention days)
- CDP Chromium version logging on supervisor/pool
- Expanded CDP shadow Launch/GTM/AEP fixtures + tests
- URL policy: locale prefixes + pagination query strip
- Deterministic `fixtures/deep_scan/` site + extraction test
- Audit dead-letter helper + terminal page-fail DLQ wiring
- Frontier resume/snapshot test coverage
- Page Scan `asyncio.Semaphore(min(5, n))` concurrency

### Phase 5–10
- Open-shadow pierce + accessible iframe discovery
- Target-manager helpers after `click_nav`; journey wiring
- Aggregator rejects `complete` when mandatory work non-terminal; skip EV with reason
- CDP evidence → engine-shape adapter for EV path
- Optional Redis inventory cache
- `capture_cdp_deep_benchmark.py` skeleton (measured-only)
- Tag Scan E2E stub
- `CDP_PHASE10_CUTOVER_CHECKLIST.md` + `env_cdp_browser_canary_percent()` (default 0)

### Explicitly **not** done (and why)

| Item | Why blocked |
|------|-------------|
| Fill `playwright-baseline.json` with real runs | Needs live Playwright capture against agreed workloads |
| Fill `cdp-deep-scan-{50,200,800}.json` measured SLAs | Needs real CDP Deep runs; inventing numbers would falsify the gate |
| Enable durable orchestration by default | Ops/Redis readiness + soak required |
| Switch default engine to nodriver | Plan Phase 10 after parity + canary |
| Remove backend Playwright | Phase 10-S3 after sign-off only |

---

## 5. Story-by-story (current)

Legend: **IMPLEMENTED** · **PARTIAL** · **NOT_IMPLEMENTED**

### Phase 0
| Story | Status | Notes |
|-------|--------|-------|
| E0-S1 Baselines | **PARTIAL** | Capture tooling exists; `runs: []` / `pending_capture` |
| E0-S2 Contracts | **IMPLEMENTED** | `cdp-scan-contract`, safety policy |
| E0-S3 ADR GO/NO-GO | **PARTIAL** | GO with constraints; measurement spikes still open |

### Phase 1
| Story | Status |
|-------|--------|
| E1-S1–S6 | **IMPLEMENTED** (S2 now includes retention cleanup) |

### Phase 2
| Story | Status |
|-------|--------|
| E2-S1–S6 | **IMPLEMENTED** at code level (live multi-URL soak still optional) |

### Phase 3
| Story | Status |
|-------|--------|
| E3-S1–S4 | **IMPLEMENTED** (live CDP path requires nodriver) |

### Phase 4
| Story | Status |
|-------|--------|
| E4-S1 | **PARTIAL** (infra + DLQ; HA/default OFF) |
| E4-S2 / S2A | **PARTIAL** |
| E4-S3 | **IMPLEMENTED** |
| E4-S4 | **PARTIAL** |
| E4-S5 | **IMPLEMENTED** when durable ON |

### Phase 5
| Story | Status |
|-------|--------|
| E5-S1 | **IMPLEMENTED** (code; live engine-port parity still soft) |
| E5-S2 | **IMPLEMENTED** |
| E5-S3 | **IMPLEMENTED** (attach-before-action still soft TODO) |
| E5-S4 | **IMPLEMENTED** |
| E5-S5 | **IMPLEMENTED** |

### Phase 6
| Story | Status |
|-------|--------|
| E6-S1–S4 | **IMPLEMENTED** for finish spine |

### Phase 7
| Story | Status |
|-------|--------|
| E7-S1–S3 | **IMPLEMENTED** |
| E7-S4 | **NOT_IMPLEMENTED** (measured SLA) |
| E7-S5 | **IMPLEMENTED** (memory + optional Redis) |

### Phase 8–9
| Story | Status |
|-------|--------|
| E8-S1–S4 | **IMPLEMENTED** |
| E9-S1–S5 | **IMPLEMENTED** |

### Phase 10
| Story | Status |
|-------|--------|
| E10-S1 | **NOT_IMPLEMENTED** |
| E10-S2 | **PARTIAL** (canary helper default 0; not driving traffic yet) |
| E10-S3 | **NOT_IMPLEMENTED** |

---

## 6. Path to true 100% exit-gate

1. Run `capture_playwright_baseline.py` for each workload **3×** → fill Phase 0.  
2. Set `AUDIT_BROWSER_ENGINE=nodriver` in staging; run Deep/Page fixture + customer soak.  
3. Set `AUDIT_DEEP_DURABLE_ORCHESTRATION=1`; prove kill/resume + DLQ.  
4. Run `capture_cdp_deep_benchmark.py` for 50/200/800 → replace synthetic fixtures.  
5. Enable `CDP_BROWSER_CANARY_PERCENT` 10 → 50 → 100 per [`CDP_PHASE10_CUTOVER_CHECKLIST.md`](./CDP_PHASE10_CUTOVER_CHECKLIST.md).  
6. After soak: remove backend Playwright production paths (E10-S3).

---

## 7. Bottom line

- **Code work for Phases 1–3, 5–6, 8–9 is effectively complete.**  
- **Phases 0, 4, 7, 10 still block a truthful 100% “success rate done” report** because they require measurement and production cutover, not more placeholder code.  
- Report scores: **~93% code · ~78% exit-gate.**  

Related: [`DEEP_AND_PAGE_SCAN_FLOW.md`](./DEEP_AND_PAGE_SCAN_FLOW.md), [`CDP_PHASE10_CUTOVER_CHECKLIST.md`](./CDP_PHASE10_CUTOVER_CHECKLIST.md), [`TAG_SCAN_SYSTEM_ANALYSIS.md`](./TAG_SCAN_SYSTEM_ANALYSIS.md).

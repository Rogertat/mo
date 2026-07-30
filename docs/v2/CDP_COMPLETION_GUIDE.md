# CDP Scan — Completion Guide

**Purpose:** Actionable roadmap to close every gap and complete the CDP Scan program.  
**Audience:** Engineering leads, backend/frontend developers, QA  
**Last updated:** 2026-07-30 (full code audit; completeness % ~77% for Phases 0–9)

**Related docs:**

| Document | Role |
|----------|------|
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full story specs, acceptance criteria, test gates |
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | Gap IDs (G-xxx) and 30 numbered steps |
| [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md) | Pending backlog by phase |
| [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) | As-built vs target architecture |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Verification vocabulary (Tag Scan frozen) |

---

## 1. Where you are today

| Metric | Value |
|--------|-------|
| **Overall program completion (Phases 0–9)** | **~77%** |
| **Phase 10 (Playwright retirement)** | **0%** |
| **Fully complete product phases** | Phase 9 Tag Scan (~98%); Phase 8 Page Scan (~95% code); Phase 1 foundation (~93% code) |
| **Production browser default** | Playwright (`AUDIT_BROWSER_ENGINE=playwright`) |
| **Deep Scan CDP discovery flag** | Default ON (`AUDIT_DEEP_CDP_DISCOVERY`) — still needs nodriver engine |
| **Durable orchestration** | Celery stack exists; `AUDIT_DEEP_DURABLE_ORCHESTRATION` default **OFF** (~52%) |
| **Completeness gates (Deep/Page)** | Wired on `runtime_finish` (~90%) |
| **ExactValidation (Deep/Page)** | Wired on finish path when `project_id > 0` (~90%) |
| **Largest remaining gaps** | Measured baselines/SLA, durable cutover, classic-engine feed-through, PW retirement |

### Phase completeness scoreboard

| Phase | Status | Completeness |
|-------|--------|--------------|
| 0 Baseline/contracts | PARTIAL | 55% |
| 1 Shared foundation | DONE (code) | 93% |
| 2 CDP runtime | PARTIAL | 67% |
| 3 Deep discovery | PARTIAL | 65% |
| 4 Durable orchestration | PARTIAL | 52% |
| 5 Interactions/journeys | PARTIAL | 78% |
| 6 Aggregation/verification | PARTIAL | 74% |
| 7 Deep UI/hardening | PARTIAL | 78% |
| 8 Page Scan | DONE (code) | 95% |
| 9 Tag Scan | DONE | 98% |
| 10 Playwright retirement | NOT STARTED | 0% |
| **0–9 overall** | — | **~77%** |

### What is already done (do not rebuild)

- Tag Scan full pipeline: discovery → parsers → XDR map → EV → gate → persist → UI
- Page Scan CDP-direct: 1–5 URLs, no BFS, gate + EV, UI/exports/E2E
- `scan_types.py`, `ScanRouter`, `CDP_SCAN_TYPES_ENABLED`, frontend scan-type picker
- Deep/Page coverage ledger, completeness gates, ExactValidation finish spine
- DB execution page/interaction writes via ledger repository
- CDP modules: collectors, supervisor, `cdp_slice`, BFS crawler, journeys
- Celery audit app/tasks (opt-in durable; page task real when nodriver)
- ExactValidation concurrency safety (session-scoped output)

---

## 2. Definition of done (program complete)

The CDP program is **complete** when all seven conditions hold:

1. **Deep Scan** uses CDP rendered-BFS + durable Celery workers — not `audit_depth="all"` via legacy `AuditOrchestrator`.
2. **Page Scan** dedicated ≤5 URL CDP path is **done in code**; keep regression coverage and optional Celery fan-out if required.
3. **Every scan type** already has ledger + gate wiring; keep Deep durable default-off path proven under restart.
4. **Deep/Page** ExactValidation is wired on finish; confirm parity fixtures and concurrent soak.
5. **Shadow compare** documents Playwright vs CDP parity before default cutover.
6. **Playwright** is removed from backend production paths after monitored soak.
7. **Docs** reflect actual wiring (status doc, plan phase table, contract).

**Reference implementation:** Tag Scan (`TagScanService`) — copy its `ledger → EV → gate → persist` pattern for Deep and Page Scan.

---

## 3. Critical path (do these in order)

```mermaid
flowchart TD
    S1[Step 1 Doc hygiene DONE]
    P0[Steps 2-5 Phase 0 Baselines ADR]
    P1[Steps 6-10 Phase 1 Ledger Gates]
    P2[Steps 11-13 Phase 2 CDP Runtime]
    P3[Steps 14-15 Phase 3 CDP BFS]
    P4[Steps 16-19 Phase 4 Celery Durability]
    P5[Steps 20-21 Phase 5 Interactions]
    P6[Steps 22-23 Phase 6 EV Aggregation]
    P7[Steps 24-26 Phase 7 Deep UI]
    P8[Steps 27-28 Phase 8 Page Scan]
    P10[Steps 29-30 Phase 10 PW Retirement]

    S1 --> P0 --> P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P10
```

**Do not skip steps.** Later work assumes earlier foundations.

**Hard prerequisites:**

| Do not start | Until |
|--------------|-------|
| Phase 8 (Page Scan CDP cutover) | Phase 7 exit gate (CDP page executor proven) |
| Phase 10 (Playwright removal) | Phases 7 + 8 exit gates + shadow parity sign-off |
| Production Deep Scan cutover | Phase 0 GO/NO-GO ADR approved |

---

## 4. Step-by-step completion checklist

Use this as your primary execution checklist. Check off each step when its **gate** passes.

### Step 1 — Documentation hygiene ✅ COMPLETE

- [x] Sync progress tracker in `CDP_SCAN_IMPLEMENTATION_PLAN.md`
- [x] Update `CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`
- [x] Link gap register and pending plan

---

### Steps 2–5 — Phase 0: Baselines, contracts, ADR, safety

**Goal:** Measure current behaviour and freeze terms before changing production paths.  
**Production impact:** None (docs + benchmarks only)

| Step | What to do | Closes | Key deliverables |
|------|------------|--------|------------------|
| **2** | Capture Playwright baselines (1/5 URL page-like, 10/50 page audits, 3 runs each) | G-003 | `docs/benchmarks/playwright-baseline.json` populated; reuse `workflow_timing.py`, `stage_timing.py` |
| **3** | Extend `cdp-scan-contract.md` with Deep/Page `coverage_summary`, `completeness_status`, `validation_status` | G-004 | Updated `docs/v2/cdp-scan-contract.md` |
| **4** | Write GO/NO-GO ADR with capacity worksheet from baselines | G-005 | `docs/v2/cdp-architecture-decision-record.md` with measured evidence |
| **5** | Document safety policy (blocked interactions, domain allowlists) | G-006 | `docs/v2/cdp-safety-policy.md` + validation hooks |

**Tasks for Step 2:**

1. Add benchmark capture script under `backend/scripts/` or `docs/benchmarks/`.
2. Instrument existing audit stages without changing behaviour.
3. Record stage timing, CPU, memory, browser launches, retries, failures, beacon counts.
4. Store at least 3 runs per workload in `playwright-baseline.json`.

**Tasks for Step 4 (ADR spikes to prove):**

1. Browser startup/shutdown, isolated contexts, OOPIF/cross-origin frames, popup auto-attach.
2. Redirects, POST-body capture, `sendBeacon`/fetch-keepalive capture.
3. Authenticated proxy flow, browser crash recovery.
4. Throughput worksheet for 50, 200, 800 pages.
5. Approve or revise 800-page / 40-minute target.

**Phase 0 exit gate:**

```powershell
cd backend
pytest tests/test_audit_workflow_timing.py tests/test_audit_stage_timing.py tests/test_audit_timing_phase6_validation.py -q --tb=short
python -c "from main import app"
```

- [ ] Step 2 complete
- [ ] Step 3 complete
- [ ] Step 4 complete (ADR = GO or revised scope)
- [ ] Step 5 complete

---

### Steps 6–10 — Phase 1: Shared foundation

**Goal:** Durable ledger, gates, and feature flags before CDP production traffic.  
**Production impact:** Additive; old path remains default without flags.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **6** | Add `CDP_SCAN_TYPES_ENABLED` feature flag; gate `ScanRouter` behind it | G-010 | `env_defaults.py`, `scan_types.py`, `base_controller.py` |
| **7** | Create `ledger_repository.py`; wire production DB writes to `audit_scan_*` tables | G-011, G-018 | `coverage/ledger_repository.py` (new), `scan_execution_queries.py`, `orchestrator.py` |
| **8** | Wire in-memory `CoverageLedger` into Deep/Page services during orchestration | G-012 | `coverage/ledger.py`, `deep_scan/service.py`, `page_scan/service.py` |
| **9** | Replace `stamp_runtime_scan_metadata` shortcut with `evaluate_deep_scan_gate` / `evaluate_page_scan_gate` | G-013, G-014, G-019, G-063 | `coverage/stamp.py`, `completeness_gate.py`, Deep/Page services |
| **10** | Pass `journeys` and `inventory_seeds` through `ScanRouter` → services | G-016 (partial) | `scan_router.py`, `analytics_presence_schemas.py` |

**Critical fix in Step 9:**

Today `stamp_runtime_scan_metadata()` derives completeness from URL counts. It must call the gate functions (same pattern as Tag Scan's `CompletenessGate.evaluate_tag_scan()`).

**Also create:**

- `backend/tests/test_scan_router_routes.py` (referenced in plan test gate, currently missing)

**Phase 1 exit gate:**

```powershell
cd backend
pytest tests/test_scan_types.py tests/test_scan_execution_models.py tests/test_scan_execution_queries.py tests/test_coverage_ledger.py tests/test_completeness_gate.py tests/test_scan_router.py tests/test_scan_router_routes.py tests/test_exact_validation_concurrency.py -q --tb=short
pytest tests/test_routers_comprehensive.py tests/test_main.py -q --tb=short
python -c "from main import app"
```

- [ ] Step 6 complete
- [ ] Step 7 complete
- [ ] Step 8 complete
- [ ] Step 9 complete
- [ ] Step 10 complete

---

### Steps 11–13 — Phase 2: CDP runtime foundation

**Goal:** Unified CDP evidence collection and Playwright parity proof before cutover.  
**Production impact:** Shadow mode first; no default cutover.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **11** | Build unified CDP network/DOM/beacon collector | G-020 | `core/browser/cdp_network_collector.py`, `cdp_data_layer_collector.py` (or unified `cdp_collector.py`) |
| **12** | Wire `CdpBrowserSupervisor` into audit + worker paths; add RSS/crash recovery | G-023, G-025 | `cdp_browser_supervisor.py`, `cdp_slice/runner.py`, `cdp_bfs_crawler.py` |
| **13** | Build shadow compare harness; wire `CDP_SHADOW_MODE` | G-021, G-022, G-026 | `core/browser/cdp_shadow_compare.py`, `tests/test_cdp_shadow_compare.py` |

**Missing files to create:**

- `backend/core/browser/cdp_network_collector.py`
- `backend/core/browser/cdp_data_layer_collector.py`
- `backend/core/browser/cdp_shadow_compare.py`
- `backend/tests/test_cdp_collector_integration.py`
- `backend/tests/test_cdp_shadow_compare.py`

**Phase 2 exit gate:**

- CDP collector passes shadow tests on agreed fixture set (≥20 URLs across Launch, GTM, AEP).
- No browser leaks in 500-page context lifecycle soak.
- `CDP_SHADOW_MODE` runs alongside Playwright without changing user-visible results.

- [ ] Step 11 complete
- [ ] Step 12 complete
- [ ] Step 13 complete

---

### Steps 14–15 — Phase 3: Deep Scan discovery

**Goal:** CDP-rendered BFS becomes default Deep Scan discovery; discovery states in DB.  
**Production impact:** Behind feature flag initially; replaces HTTP-only BFS when enabled.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **14** | Redis-backed discovery frontier (survives restart) | G-032 | `deep_scan/frontier.py` (exists; wire Redis as default for durable path) |
| **15** | Promote CDP BFS from opt-in to feature-flagged default; write discovery ledger rows | G-030, G-031, G-033, G-034, G-035 | `cdp_bfs_crawler.py`, `inventory_reconciler.py`, `ledger_repository.py` |

**Current problem:** `DeepScanService` defaults to `legacy_http_crawler`. Plan forbids HTTP/sitemap as the sole Deep Scan discovery method.

**Integration test to add:**

- Deterministic fixture site: multi-level links, JS-created links, SPA route, sitemap-only URL, redirect, duplicate query URL, unreachable URL.

**Phase 3 exit gate:**

```powershell
pytest tests/test_deep_scan_cdp_discovery.py tests/test_deep_scan_url_policy.py tests/test_inventory_reconciler.py -q
```

- Frontier state survives process restart.
- Seed-only orphans represented in inventory.
- [ ] Step 14 complete
- [ ] Step 15 complete

---

### Steps 16–19 — Phase 4: Durable orchestration

**Goal:** Deep Scan survives API restarts; real per-page work in Celery workers.  
**Production impact:** New worker path; legacy orchestrator remains fallback until cutover.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **16** | Production Celery worker startup script + health checks | G-040 | `audit_celery_app.py`, `run-audit-worker.bat` (new), worker docs |
| **17** | Implement real `scan_page_task` (CDP page audit, not ledger stub) | G-042, G-044 | `audit_tasks.py`, `cdp_slice/runner.py`, `scan_execution_queries.py` |
| **18** | `DeepScanService` enqueues Celery work instead of in-process orchestrator | G-041, G-043, G-045, G-015 | `deep_scan/service.py`, `orchestrator.py`, `state_machine.py`, `scan_router.py` |
| **19** | Cancel + Redis progress bridge for cross-process WebSocket | G-046, G-047, G-048, G-049 | `audit_progress_bridge.py`, `main.py`, `scheduler.py` |

**Critical fix in Step 17:**

Today `scan_page_task` only leases and marks pages complete — it does not run browser/audit work. It must:

1. Atomically lease a page.
2. Acquire host-local CDP slot.
3. Run page collection (interactions, beacons, data layer).
4. Persist result and release lease.
5. Retry once for retryable failures.

**Also implement:**

- `per_domain_concurrency` enforcement (config exists but is not enforced).
- Redis page ledger (flag `AUDIT_DEEP_PAGE_LEDGER_REDIS` exists but always returns in-memory).

**Phase 4 exit gate:**

```powershell
pytest tests/test_deep_scan_state_machine.py tests/test_deep_scan_page_ledger.py tests/test_deep_scan_durable_orchestrator.py tests/test_audit_tasks_eager.py tests/test_audit_progress_bridge.py -q
```

- No stuck `RUNNING` scan after forced restart.
- No duplicate page execution from task redelivery.
- Cancel stops new leases.

- [ ] Step 16 complete
- [ ] Step 17 complete
- [ ] Step 18 complete
- [ ] Step 19 complete

---

### Steps 20–21 — Phase 5: CDP interaction and journeys

**Goal:** Full interaction evidence on CDP path; journeys execute with safety classification.  
**Production impact:** CDP interaction becomes default for durable Deep Scan.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **20** | Port CTA/form/scroll/frame/popup probes to CDP; wire action engine execution | G-050, G-053, G-054 | `interaction/cdp/action_engine.py`, `cdp_slice/runner.py`, `interaction/*` |
| **21** | Wire `journey_runner.py` to Deep/Page services; safety skips in interaction DB | G-051, G-052, G-016, G-017, G-055 | `deep_scan/journey_runner.py`, `scan_execution_queries.py` |

**Current gaps:**

- `action_engine.py` has planning helpers only (`build_action_plan`) — no CDP click/fill execution.
- `journey_runner.py` exists but is never called from production.
- `journeys` request field is validated but not executed.

**Create:**

- `backend/tests/test_cdp_interaction_parity.py` — compare CDP vs Playwright on golden fixtures.

**Phase 5 exit gate:**

- No destructive default actions.
- Every skip/failure has a ledger reason.
- Mandatory beacon recall ≥ 99.5% on golden fixtures.

- [ ] Step 20 complete
- [ ] Step 21 complete

---

### Steps 22–23 — Phase 6: Aggregation and verification

**Goal:** Deep/Page finish path matches Tag Scan: aggregator → EV → gate → persist.  
**Production impact:** Trustworthy Deep/Page reports with independent completeness and validation status.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **22** | Wire `run_exact_validation_from_runtime` on Deep/Page finish path | G-060, G-061 | `aggregation/exact_validation_adapter.py`, orchestrator finish path |
| **23** | Wire `audit_aggregator` from durable ledger; emit WebSocket once after gate | G-062, G-064, G-065, G-066 | `audit_aggregator.py`, `completeness_gate.py`, `websocket_manager.py` |

**Current gaps:**

- `exact_validation_adapter.py` is test-only (no production caller).
- `audit_aggregator` only runs when `nodriver_enabled()` — Playwright path skips it.
- `validation_status` not persisted on Deep/Page `evidence_summary`.

**Target finish path (mirror Tag Scan):**

```text
page tasks complete
  → audit_aggregator (deterministic merge from ledger)
  → run_exact_validation_from_runtime (audit-scoped EV)
  → evaluate_deep_scan_gate / evaluate_page_scan_gate
  → persist evidence_summary + completeness_status + validation_status
  → emit WebSocket completion once
```

**Phase 6 exit gate:**

```powershell
pytest tests/test_audit_aggregator.py tests/test_exact_validation_adapter.py tests/test_completeness_gate.py -q
```

- Complete scans expose both `completeness_status` and `validation_status`.
- Partial scans cannot appear fully covered.

- [ ] Step 22 complete
- [ ] Step 23 complete

---

### Steps 24–26 — Phase 7: Deep Scan UI and enterprise hardening

**Goal:** Deep Scan UX parity with Tag Scan; prove scale targets.  
**Production impact:** User-facing Deep Scan on CDP path.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **24** | Deep Scan results UI (badges, coverage summary, exports) | G-070, G-072, G-075 | `frontend/lib/deep-scan-results.ts`, `frontend/components/deep-scan-summary.tsx` |
| **25** | Progress UI from ledger; cancel/retry/partial download | G-071, G-073 | `audit-dashboard.tsx`, `audit-loading.tsx`, API endpoints |
| **26** | 50/200/800-page acceptance benchmarks | G-074, G-076 | `docs/benchmarks/cdp-deep-scan-*.json` |

**Frontend work:**

- Show plain-language stages: Preparing → Discovering → Checking pages → Journeys → Verifying → Report.
- Show pages found / checked / needing retry (from ledger, not Celery terminology).
- Completeness and validation badges (reuse Tag Scan pattern from `tag-scan-summary.tsx`).
- Playwright E2E: start Deep Scan, observe progress, render complete and partial results.

**Phase 7 exit gate:**

- 800-page target measured (or revised per Phase 0 ADR).
- Restart/cancel/retry tests pass.
- Controlled canary enabled.

- [x] Step 24 complete (Deep Scan summary/badges/exports + inventory cache line)
- [x] Step 25 complete (progress stages, cancel, retry-failed API/UI, partial download)
- [x] Step 26 complete (synthetic `cdp-deep-scan-{50,200,800}.json` templates; measured runs still required for SLA sign-off)

Run gate: `.\backend\scripts\run_phase7_test_gate.ps1`
---

### Steps 27–28 — Phase 8: Page Scan product

**Goal:** Dedicated ≤5 URL CDP path without BFS or legacy orchestrator.  
**Depends on:** Phase 7 exit (reuses proven CDP page executor).

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **27** | Replace `PageScanService` orchestrator delegation with CDP page tasks | G-080, G-081 | `page_scan/service.py`, `audit_tasks.py` |
| **28** | Page Scan UI (per-page coverage, optional journey, E2E) | G-082, G-083, G-084, G-085 | `page-scan-results.ts`, `page-scan-summary.tsx` |

**Current problem:** `PageScanService` calls `AuditOrchestrator.create_comprehensive_audit()` — Playwright default.

**Already done (keep):**

- 5-URL contract enforced backend + frontend.
- Wizard with URL editor and scope disclaimer in `audit-depth-dialog.tsx`.

**Phase 8 exit gate:**

- 0 and 6 URLs rejected; 5 URLs run without BFS.
- One failed URL → partial status, not false "complete".
- Playwright E2E for Page Scan flow.

- [x] Step 27 complete (`PageScanService` CDP direct path; no `AuditOrchestrator` / BFS)
- [x] Step 28 complete (page-scan summary UI, per-page coverage, export, E2E spec)

Run gate: `.\backend\scripts\run_phase8_test_gate.ps1`  
Optional E2E: `cd frontend; npx playwright test e2e/page-scan-results.spec.ts`

---

### Steps 29–30 — Phase 10: Playwright retirement

**Goal:** Remove Playwright from backend production after monitored soak.  
**Depends on:** Phases 7 + 8 exit gates + shadow parity sign-off.

| Step | What to do | Closes | Key files |
|------|------------|--------|-----------|
| **29** | Inventory all Playwright imports; staged cutover 10% → 50% → 100% | G-100, G-101, G-105 | Across `backend/core/`; rollout flags |
| **30** | Remove Playwright deps, pool, obsolete UI | G-102, G-103, G-104, G-110, G-111 | `requirements.txt`, `pool.py`, `audit-depth-step.tsx` |

**Modules still using Playwright (must migrate):**

- `core/audit/orchestrator.py`
- `core/audit/engines/launch.py`, `gtm.py`, `aep.py`
- `core/interaction/cta_engine.py`, `form_engine.py`, `scroll_engine.py`
- `core/validate/sync_run.py`
- `core/browser/pool.py`
- heal, proof, quick_scan paths

**Phase 10 exit gate:**

- Full test suite green.
- No Playwright imports in production paths.
- Rollback runbook documented.

- [ ] Step 29 complete
- [ ] Step 30 complete

---

### Optional — Phase 9: Tag Scan extensions

Can run anytime after Tag Scan TS-7. Does not block Deep/Page.

| Step | What to do | Closes |
|------|------------|--------|
| 9a | Tag Scan E2E Playwright UI flow | G-090 |
| 9b | Golden parser fixtures (corrupt/oversized containers) | G-091 |
| 9c | Authenticated Reactor / GTM API adapters | G-092 |
| 9d | Tag → Deep config/runtime compare reports | G-093 |
| 9e | TS-4 v2 field-level eVar/prop validation | G-094 |

---

## 5. Gap register summary (all open items)

### Phase 0 — Baselines & governance (4 open)

| ID | Gap | Priority |
|----|-----|----------|
| G-003 | Playwright baseline benchmarks (empty JSON) | P0 |
| G-004 | Platform-wide contract freeze for Deep/Page | P0 |
| G-005 | GO/NO-GO ADR with measured spike evidence | P0 |
| G-006 | Safety policy document | P0 |

### Phase 1 — Shared foundation (10 open)

| ID | Gap |
|----|-----|
| G-010 | `CDP_SCAN_TYPES_ENABLED` feature flag |
| G-011 | `ledger_repository.py` |
| G-012 | Wire `CoverageLedger` into Deep/Page path |
| G-013 | Wire `evaluate_deep_scan_gate` on finish |
| G-014 | Wire `evaluate_page_scan_gate` on finish |
| G-015 | `ScanRouter` durable enqueue |
| G-016 | `journeys` runtime execution |
| G-017 | `audit_scan_journeys` DB writes |
| G-018 | Production writes to `audit_scan_*` tables |
| G-019 | Replace URL-count stamp with full gate |

### Phase 2 — CDP runtime (5 open)

| ID | Gap |
|----|-----|
| G-020 | `cdp_collector.py` (network/DOM/beacon) |
| G-021 | `shadow_compare.py` |
| G-022 | Wire `CDP_SHADOW_MODE` |
| G-023 | Wire `CdpBrowserSupervisor` into audit paths |
| G-025 | Screenshot policy wired to pipeline |
| G-026 | `cdp_slice` integrated with ledger + EV |

### Phase 3 — Discovery (4 open)

| ID | Gap |
|----|-----|
| G-030 | CDP BFS as default Deep Scan discovery |
| G-031 | Full frontier module per plan |
| G-032 | Redis frontier for discovery state |
| G-033 | Discovery ledger writes to DB |

### Phase 4 — Durable orchestration (9 open)

| ID | Gap |
|----|-----|
| G-040 | Production Celery worker startup |
| G-041 | `AUDIT_DEEP_DURABLE_ORCHESTRATION` cutover |
| G-042 | Real `scan_page_task` (not stub) |
| G-043 | Replace in-process `AuditOrchestrator` in Deep Scan |
| G-044 | DB lease writes |
| G-045 | Restart-safe resume |
| G-046 | Cancel semantics (DB + Redis) |
| G-048 | Capacity controls enforced |
| G-049 | Durable discovery task |

### Phase 5 — Interactions (6 open)

| ID | Gap |
|----|-----|
| G-050 | Full interaction probe parity |
| G-051 | Wire `journey_runner.py` |
| G-052 | Safety classifier → interaction DB rows |
| G-053 | CDP action engine execution |
| G-054 | Evidence correlation in durable path |
| G-055 | `test_cdp_interaction_parity.py` |

### Phase 6 — Aggregation & verification (7 open)

| ID | Gap |
|----|-----|
| G-060 | Wire runtime EV on finish path |
| G-061 | `validation_status` on Deep/Page |
| G-062 | Aggregator from durable ledger (all paths) |
| G-063 | Gate thresholds in production |
| G-064 | Ledger invariants on Deep/Page |
| G-065 | WebSocket completion after gate |
| G-066 | Rich `coverage_summary` on Deep/Page |

### Phase 7 — Deep UI (6 open)

| ID | Gap |
|----|-----|
| G-070 | `deep-scan-results.ts` + `deep-scan-summary.tsx` |
| G-071 | Progress UI from ledger |
| G-072 | Completeness/validation badges for Deep Scan |
| G-073 | Cancel/retry/partial download |
| G-074 | 50/200/800-page acceptance benchmarks |
| G-075 | Coverage in CSV/XLSX exports |

### Phase 8 — Page Scan (closed)

| ID | Gap |
|----|-----|
| G-080 | Dedicated CDP pipeline (no orchestrator) — DONE |
| G-081 | Skip BFS and Redis frontier — DONE |
| G-082 | `page-scan-results.ts` + `page-scan-summary.tsx` — DONE |
| G-083 | Per-page coverage UI — DONE |
| G-084 | Optional bounded journey — DONE |
| G-085 | Page Scan Playwright E2E — DONE |

### Phase 10 — Playwright retirement (6 open)

| ID | Gap |
|----|-----|
| G-100 | Inventory Playwright imports |
| G-101 | Staged cutover flags |
| G-102 | Remove Playwright from requirements |
| G-103 | Remove Playwright pool |
| G-104 | Deprecate `audit_depth` UI |
| G-105 | Rollback runbook |

---

## 6. Files to create (missing today)

| File | Phase | Purpose |
|------|-------|---------|
| `backend/scripts/capture_playwright_baseline.py` | 0 | Benchmark capture runner |
| `docs/v2/cdp-safety-policy.md` | 0 | Safety policy document |
| `backend/core/audit/coverage/ledger_repository.py` | 1 | Idempotent DB ledger writes |
| `backend/tests/test_scan_router_routes.py` | 1 | Router integration tests |
| `backend/core/browser/cdp_network_collector.py` | 2 | CDP network evidence |
| `backend/core/browser/cdp_data_layer_collector.py` | 2 | CDP data layer evidence |
| `backend/core/browser/cdp_shadow_compare.py` | 2 | Playwright vs CDP parity |
| `backend/tests/test_cdp_collector_integration.py` | 2 | Collector integration tests |
| `backend/tests/test_cdp_shadow_compare.py` | 2 | Shadow compare tests |
| `backend/tests/test_cdp_interaction_parity.py` | 5 | Interaction parity suite |
| `backend/run-audit-worker.bat` | 4 | Celery worker startup |
| `frontend/lib/deep-scan-results.ts` | 7 | Deep Scan result helpers |
| `frontend/components/deep-scan-summary.tsx` | 7 | Deep Scan results UI |
| `frontend/lib/page-scan-results.ts` | 8 | Page Scan result helpers |
| `frontend/components/page-scan-summary.tsx` | 8 | Page Scan results UI |
| `docs/benchmarks/cdp-deep-scan-50.json` | 7 | 50-page acceptance |
| `docs/benchmarks/cdp-deep-scan-200.json` | 7 | 200-page acceptance |
| `docs/benchmarks/cdp-deep-scan-800.json` | 7 | 800-page acceptance |

---

## 7. Environment flags reference

| Flag | Default | When to enable |
|------|---------|----------------|
| `CDP_SCAN_TYPES_ENABLED` | not implemented | Step 6 — gate new scan paths |
| `CDP_ENABLED` | `false` | Step 11+ — CDP runtime |
| `CDP_SHADOW_MODE` | `false` | Step 13 — parity testing |
| `AUDIT_BROWSER_ENGINE` | `playwright` | Step 17+ — nodriver page execution |
| `AUDIT_DEEP_CDP_DISCOVERY` | `false` | Step 15 — CDP BFS discovery |
| `AUDIT_DEEP_FRONTIER_REDIS` | `false` | Step 14 — Redis frontier |
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | `false` | Step 18 — Celery cutover |
| `AUDIT_DEEP_STATE_REDIS` | `false` | Step 18 — state persistence |
| `AUDIT_DEEP_PAGE_LEDGER_REDIS` | `false` | Step 17 — Redis page ledger (needs implementation) |

---

## 8. Test gates by phase

| Phase | Command |
|-------|---------|
| 0 | `pytest tests/test_audit_workflow_timing.py tests/test_audit_stage_timing.py -q` |
| 1 | `pytest tests/test_scan_types.py tests/test_scan_execution_*.py tests/test_coverage_ledger.py tests/test_completeness_gate.py tests/test_scan_router*.py tests/test_exact_validation_concurrency.py -q` |
| 2 | `pytest tests/test_cdp_config.py tests/test_cdp_browser_supervisor.py tests/test_cdp_waits.py tests/test_cdp_shadow_compare.py tests/test_cdp_collector_integration.py -q` |
| 3 | `pytest tests/test_deep_scan_cdp_discovery.py tests/test_deep_scan_url_policy.py tests/test_inventory_reconciler.py tests/test_deep_scan_frontier.py -q` |
| 4 | `pytest tests/test_deep_scan_state_machine.py tests/test_deep_scan_page_ledger.py tests/test_audit_tasks_eager.py tests/test_audit_progress_bridge.py -q` |
| 5 | `pytest tests/test_cdp_interaction_inventory.py tests/test_cdp_safety_policy.py tests/test_cdp_action_engine.py tests/test_cdp_evidence_window.py tests/test_journey_runner.py tests/test_cdp_interaction_parity.py -q` |
| 6 | `pytest tests/test_audit_aggregator.py tests/test_exact_validation_adapter.py tests/test_completeness_gate.py -q` |
| 9 (regression) | `.\backend\scripts\run_tag_scan_verification_test_gate.ps1` |

---

## 9. Recommended team allocation

| Track | Steps | Skills | Duration estimate* |
|-------|-------|--------|-------------------|
| **A — Foundation** | 2–10 | Backend, DB, API | 3–4 weeks |
| **B — CDP runtime** | 11–15 | Backend, browser automation | 3–4 weeks |
| **C — Durability** | 16–19 | Backend, Celery, Redis | 3–4 weeks |
| **D — Interactions + EV** | 20–23 | Backend, validation | 3–4 weeks |
| **E — UI + scale** | 24–28 | Frontend + backend | 3–4 weeks |
| **F — Retirement** | 29–30 | Full stack, ops | 2–3 weeks |

\*Estimates assume one focused engineer per track with sequential step dependencies. Parallel tracks possible only where dependencies allow (e.g., Phase 9 extensions anytime).

---

## 10. Cursor handoff prompt (per step)

```text
Implement Step <N> from docs/v2/CDP_COMPLETION_GUIDE.md.
Follow the linked story in docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md.
Use docs/v2/cdp-scan-contract.md for verification terms.
Do not change unrelated scan paths. Run the step gate and stop.
```

**Example — next step to implement:**

```text
Implement Step 2 from docs/v2/CDP_COMPLETION_GUIDE.md (Phase 0 Playwright baselines).
Story: E0-S1 in docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md.
Do not change browser behaviour or API contracts.
Add benchmark capture script and populate docs/benchmarks/playwright-baseline.json.
Run the Phase 0 test gate and stop.
```

---

## 11. Quick progress tracker

Copy this into your sprint board:

```
Phase 0  [ ] Step 2  [ ] Step 3  [ ] Step 4  [ ] Step 5
Phase 1  [ ] Step 6  [ ] Step 7  [ ] Step 8  [ ] Step 9  [ ] Step 10
Phase 2  [ ] Step 11 [ ] Step 12 [ ] Step 13
Phase 3  [ ] Step 14 [ ] Step 15
Phase 4  [ ] Step 16 [ ] Step 17 [ ] Step 18 [ ] Step 19
Phase 5  [ ] Step 20 [ ] Step 21
Phase 6  [ ] Step 22 [ ] Step 23
Phase 7  [x] Step 24 [x] Step 25 [x] Step 26
Phase 8  [x] Step 27 [x] Step 28
Phase 10 [ ] Step 29 [ ] Step 30

DONE: Step 1 (docs), Phase 9 Tag Scan (product + verification)
```

---

*This guide synthesizes the gap register, pending plan, and codebase audit. Update it when steps complete.*

# CDP Gap Register & Step-by-Step Implementation

**Purpose:** Single checklist of **every gap** between today’s codebase and the CDP target architecture, with an ordered step-by-step implementation sequence.

**Sources (code-verified 2026-07-30):**
- [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) — as-built vs target
- [`CDP_PENDING_IMPLEMENTATION_PLAN.md`](./CDP_PENDING_IMPLEMENTATION_PLAN.md) — phase backlog
- [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) — full story specs & test gates
- [`cdp-scan-contract.md`](./cdp-scan-contract.md) — verification vocabulary

**How to use this doc:**
1. Work **steps in order** — each step lists prerequisite steps.
2. Check off gaps (`G-xxx`) as you close them.
3. Run the **test gate** at the end of each step before moving on.
4. For story detail, jump to the linked phase in `CDP_SCAN_IMPLEMENTATION_PLAN.md`.

---

## 1. What is already done (do not re-implement)

| Area | Status | Key paths |
|------|--------|-----------|
| Tag Scan product | **DONE** | `backend/core/audit/tag_scan/*`, `TagScanService` |
| Tag Scan verification TS-0 → TS-7 | **DONE** | `coverage/tag_scan_ledger.py`, `completeness_gate.py`, `tag_scan/exact_validation_adapter.py` |
| Tag Scan frontend | **DONE** | `frontend/lib/tag-scan-results.ts`, `components/tag-scan-summary.tsx` |
| `scan_type` API + validation | **DONE** | `models/analytics_presence_schemas.py`, `core/audit/scan_types.py` |
| `ScanRouter` (all 3 types) | **PARTIAL** | `core/audit/scan_router.py` — routes tag/deep/page; still in-process threads |
| `PageScanService` entry path | **PARTIAL** | `core/audit/page_scan/service.py` — delegates to `AuditOrchestrator` |
| `DeepScanService` entry path | **PARTIAL** | `core/audit/deep_scan/service.py` — legacy crawl + opt-in CDP BFS |
| Frontend scan-type picker + schedule | **DONE** | `scan-type-picker.tsx`, `audit-depth-dialog.tsx`, `app/schedule/page.tsx` |
| `cdp_slice` nodriver interactions | **PARTIAL** | `core/audit/cdp_slice/*` — opt-in via `AUDIT_BROWSER_ENGINE=nodriver` |
| Celery audit scaffolding | **PARTIAL** | `core/jobs/audit_celery_app.py`, `audit_tasks.py` — not production cutover |
| CDP BFS crawler (opt-in) | **PARTIAL** | `core/audit/deep_scan/cdp_bfs_crawler.py` — `AUDIT_DEEP_CDP_DISCOVERY=1` |
| DB execution table models | **PARTIAL** | `models/scan_execution.py` — no production writes |
| Deep/Page gate functions | **PARTIAL** | `evaluate_deep_scan_gate`, `evaluate_page_scan_gate` — tests only |
| Runtime EV adapter | **PARTIAL** | `aggregation/exact_validation_adapter.py` — tests only |

**Program completion today: ~25–30%.** Tag Scan + routing shell are real; Deep/Page durability and verification spine are not.

---

## 2. Complete gap register

Status: **OPEN** = not done | **PARTIAL** = scaffold exists, not wired | **DONE** = skip

### 2.1 Documentation & governance

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-001 | Stale status doc (page_scan routing, Celery, BFS, inventory_seeds) | **DONE** | X |
| G-002 | Stale plan phase table (`CDP_SCAN_IMPLEMENTATION_PLAN.md` §progress) | **DONE** | X |
| G-003 | Playwright baseline benchmarks (`docs/benchmarks/playwright-baseline.json`) | OPEN | 0 |
| G-004 | Platform-wide contract freeze for Deep/Page fields | OPEN | 0 |
| G-005 | GO/NO-GO ADR — 800-page / 40-minute feasibility | OPEN | 0 |
| G-006 | Safety policy (blocked interactions, domain allowlists) | OPEN | 0 |

### 2.2 Phase 1 — Shared foundation

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-010 | `CDP_SCAN_TYPES_ENABLED` feature flag + 422 for invalid combos | OPEN | 1 |
| G-011 | `ledger_repository.py` — idempotent DB writes for execution ledger | OPEN | 1 |
| G-012 | Wire `CoverageLedger` into Deep/Page orchestration path | OPEN | 1 |
| G-013 | Wire `evaluate_deep_scan_gate` on Deep Scan finish path | OPEN | 1 |
| G-014 | Wire `evaluate_page_scan_gate` on Page Scan finish path | OPEN | 1 |
| G-015 | `ScanRouter` durable enqueue (not `run_in_executor` threads) | OPEN | 1 |
| G-016 | `journeys` runtime execution (not schema validation only) | OPEN | 1 |
| G-017 | `audit_scan_journeys` DB writes | OPEN | 1 |
| G-018 | Production writes to `audit_scan_pages` / interactions / attempts | OPEN | 1 |
| G-019 | `stamp_runtime_scan_metadata` uses full gate (not URL-count shortcut) | OPEN | 1 |

**Already partial (extend, don’t rebuild):**
- `inventory_seeds` consumed on Deep Scan CDP path when `AUDIT_DEEP_CDP_DISCOVERY=1`
- `models/scan_execution.py` + migration + query helpers (test-only today)

### 2.3 Phase 2 — CDP runtime

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-020 | `cdp_collector.py` — network/DOM/beacon evidence collector | OPEN | 2 |
| G-021 | `shadow_compare.py` — Playwright vs CDP parity harness | OPEN | 2 |
| G-022 | Wire `CDP_SHADOW_MODE` to shadow harness | OPEN | 2 |
| G-023 | Wire `CdpBrowserSupervisor` into audit + worker paths | OPEN | 2 |
| G-024 | CDP readiness waits (no `networkidle`, bounded timeouts) | PARTIAL | 2 |
| G-025 | Screenshot policy for CDP path | OPEN | 2 |
| G-026 | `cdp_slice` integrated with ledger + EV (not standalone) | OPEN | 2 |

**Already partial:** `cdp_config.py`, `cdp_client.py`, `cdp_browser_supervisor.py`, `nodriver_pool.py`, `cdp_slice/*`

### 2.4 Phase 3 — Deep Scan discovery

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-030 | CDP rendered BFS as **default** Deep Scan discovery | OPEN | 3 |
| G-031 | `bfs_frontier.py` — full frontier module per plan | OPEN | 3 |
| G-032 | Redis frontier for discovery state | OPEN | 3 |
| G-033 | Discovery ledger writes (page states in DB) | OPEN | 3 |
| G-034 | Inventory reconciliation as default (not opt-in flag only) | PARTIAL | 3 |
| G-035 | URL normalization + domain policy enforcement | PARTIAL | 3 |

**Already partial:** `cdp_bfs_crawler.py`, `inventory_reconciler.py`, `inventory_cache.py`

### 2.5 Phase 4 — Durable orchestration

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-040 | Production Celery worker startup (not test-only) | OPEN | 4 |
| G-041 | `AUDIT_DEEP_DURABLE_ORCHESTRATION` production cutover | OPEN | 4 |
| G-042 | Real `scan_page_task` (runs page audit, not stub) | OPEN | 4 |
| G-043 | Replace `DeepScanService` → in-process `AuditOrchestrator` | OPEN | 4 |
| G-044 | DB lease writes (`lease_owner`, `lease_heartbeat_at`) | OPEN | 4 |
| G-045 | Restart-safe resume (no duplicate/lost pages) | OPEN | 4 |
| G-046 | Cancel semantics (DB + Redis, worker checks) | OPEN | 4 |
| G-047 | WebSocket progress via Redis bridge (`audit_progress_bridge`) | PARTIAL | 4 |
| G-048 | Capacity controls (per-domain, per-customer concurrency) | OPEN | 4 |
| G-049 | Durable discovery task (`audit-discovery` queue) | OPEN | 4 |

**Already partial:** `audit_celery_app.py`, `audit_tasks.py`, `deep_scan/orchestrator.py`, `state_machine.py`, `page_ledger.py`

### 2.6 Phase 5 — CDP interaction & journeys

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-050 | Full interaction probe parity (CTA/form/scroll/frames/popups) | OPEN | 5 |
| G-051 | Wire `journey_runner.py` to ScanRouter / DeepScanService | OPEN | 5 |
| G-052 | Safety classifier + skip reasons in interaction DB rows | OPEN | 5 |
| G-053 | CDP action engine (port from Playwright interaction) | OPEN | 5 |
| G-054 | Evidence correlation (beacon IDs ↔ interactions) | OPEN | 5 |
| G-055 | `test_cdp_interaction_parity.py` — fixture parity suite | OPEN | 5 |

**Already partial:** `cdp_slice` catalogs, `deep_scan/journey_runner.py` (tests only)

### 2.7 Phase 6 — Aggregation & verification

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-060 | Wire `run_exact_validation_from_runtime` on finish path | OPEN | 6 |
| G-061 | `validation_status` on Deep/Page final `evidence_summary` | OPEN | 6 |
| G-062 | `audit_aggregator` merge from durable ledger (all paths) | OPEN | 6 |
| G-063 | Gate thresholds applied in production (5% page failure, etc.) | OPEN | 6 |
| G-064 | Ledger invariants enforced on Deep/Page | OPEN | 6 |
| G-065 | WebSocket completion emitted once after gate | OPEN | 6 |
| G-066 | Rich `coverage_summary` on Deep/Page (parity with Tag Scan) | OPEN | 6 |

**Already partial:** `audit_aggregator.py` (nodriver per-URL only), `exact_validation_adapter.py` (tests only), `stamp.py`

### 2.8 Phase 7 — Deep Scan UI & hardening

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-070 | `deep-scan-results.ts` + `deep-scan-summary.tsx` | DONE | 7 |
| G-071 | Progress UI from ledger (attempted/complete/skipped pages) | DONE | 7 |
| G-072 | Completeness / validation badges for Deep Scan | DONE | 7 |
| G-073 | Cancel / retry / partial download with warning | DONE | 7 |
| G-074 | 50 / 200 / 800-page acceptance benchmarks | PARTIAL (synthetic templates; measured runs pending) | 7 |
| G-075 | Shared `coverage_summary` in CSV/XLSX exports | DONE | 7 |
| G-076 | Incremental URL cache UI surfacing | DONE | 7 |

**Already partial:** Dashboard scan-type label, generic `audit-coverage-summary.tsx`

### 2.9 Phase 8 — Page Scan product

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-080 | Dedicated ≤5-URL CDP pipeline (no `AuditOrchestrator`) | DONE | 8 |
| G-081 | Page Scan skips BFS and Redis frontier | DONE | 8 |
| G-082 | `page-scan-results.ts` + `page-scan-summary.tsx` | DONE | 8 |
| G-083 | Per-page coverage UI | DONE | 8 |
| G-084 | Optional bounded journey for Page Scan | DONE (≤1 journey; existing contract) | 8 |
| G-085 | Page Scan Playwright E2E flow | DONE (`e2e/page-scan-results.spec.ts`) | 8 |

**Already partial:** `PageScanService` + `ScanRouter` routing, frontend URL picker wizard

### 2.10 Phase 9 — Tag Scan extensions (optional)

| ID | Gap | Status | Priority |
|----|-----|--------|----------|
| G-090 | Tag Scan E2E Playwright UI flow | OPEN | P2 |
| G-091 | Golden fixtures (corrupt/oversized containers) | OPEN | P3 |
| G-092 | Authenticated Reactor / GTM API adapters | OPEN | P3 |
| G-093 | Tag → Deep config/runtime compare reports | OPEN | P3 |
| G-094 | TS-4 v2 field-level eVar/prop validation | OPEN | P3 |

### 2.11 Phase 10 — Playwright retirement

| ID | Gap | Status | Phase |
|----|-----|--------|-------|
| G-100 | Inventory all Playwright imports (audit, heal, proof, quick_scan, validate) | OPEN | 10 |
| G-101 | Feature-flag cutover: internal → 10% → 50% → 100% | OPEN | 10 |
| G-102 | Remove Playwright from `requirements.txt` | OPEN | 10 |
| G-103 | Remove `core/browser/pool.py` Playwright pool | OPEN | 10 |
| G-104 | Deprecate `audit_depth` UI (API compatibility window) | OPEN | 10 |
| G-105 | Rollback runbook for soak period | OPEN | 10 |

### 2.12 Frontend cleanup (minor)

| ID | Gap | Status |
|----|-----|--------|
| G-110 | Retire orphaned `audit-depth-step.tsx` | OPEN |
| G-111 | Schedule page Tag/Deep info banners (wizard has them) | OPEN |

**Total open gaps: 54 required + 5 optional (Phase 9)** — 2 closed in Step 1

---

## 3. Step-by-step implementation

Each step is one PR-sized unit (or a small PR series). **Do not skip steps** — later steps assume earlier foundations.

### Legend

| Symbol | Meaning |
|--------|---------|
| **Closes** | Gap IDs resolved |
| **Depends** | Prior step numbers |
| **Spec** | Story ID in `CDP_SCAN_IMPLEMENTATION_PLAN.md` |
| **Gate** | Commands/tests to pass before next step |

---

### Step 1 — Documentation hygiene ✅ COMPLETE (2026-07-30)

| | |
|---|---|
| **Goal** | Align docs with codebase so team doesn’t implement against stale assumptions |
| **Closes** | G-001, G-002 |
| **Depends** | — |
| **Work** | Update `CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md` §3–5; update plan phase table; link this doc |
| **Files** | `docs/v2/CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`, `docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md` |
| **Gate** | Peer review; no code changes |
| **Delivered** | Progress tracker synced; scaffold inventory §3.7 added; documentation map §6 added; cross-links in all CDP docs |

---

### Step 2 — Phase 0: Playwright baselines

| | |
|---|---|
| **Goal** | Reproducible performance baseline before CDP cutover |
| **Closes** | G-003 |
| **Depends** | Step 1 |
| **Spec** | E0-S1 |
| **Work** | Instrument 1/5 URL, 10-page, 50-page Playwright runs; store JSON + README |
| **Files** | `docs/benchmarks/playwright-baseline.json`, `docs/benchmarks/README.md`; reuse `workflow_timing.py`, `stage_timing.py` |
| **Gate** | `pytest tests/test_audit_workflow_timing.py tests/test_audit_stage_timing.py -q` |

---

### Step 3 — Phase 0: Contract freeze for Deep/Page

| | |
|---|---|
| **Goal** | Extend verification vocabulary beyond Tag Scan |
| **Closes** | G-004 |
| **Depends** | Step 1 |
| **Spec** | E0-S2 |
| **Work** | Add Deep/Page `coverage_summary`, `completeness_status`, `validation_status` field definitions to `cdp-scan-contract.md` |
| **Files** | `docs/v2/cdp-scan-contract.md` |
| **Gate** | Architecture review sign-off |

---

### Step 4 — Phase 0: GO/NO-GO ADR

| | |
|---|---|
| **Goal** | Decide if 800-page / 40-minute target is feasible |
| **Closes** | G-005 |
| **Depends** | Step 2 |
| **Spec** | E0-S3 |
| **Work** | Capacity worksheet from baselines; write ADR with GO or revised targets |
| **Files** | `docs/v2/cdp-architecture-decision-record.md` |
| **Gate** | ADR approved; **do not start Step 5 on NO-GO without revised scope** |

---

### Step 5 — Phase 0: Safety policy

| | |
|---|---|
| **Goal** | Document blocked interactions and domain allowlists |
| **Closes** | G-006 |
| **Depends** | Step 3 |
| **Spec** | E0-S4 |
| **Work** | Policy doc + validation hook stubs in `scan_types.py` |
| **Files** | `docs/v2/cdp-safety-policy.md`, `backend/core/audit/scan_types.py` |
| **Gate** | Policy reviewed; Phase 0 exit gate complete |

**Phase 0 exit:** Steps 2–5 complete. No production behaviour changed.

---

### Step 6 — Phase 1: Feature flag `CDP_SCAN_TYPES_ENABLED`

| | |
|---|---|
| **Goal** | Gate new scan paths behind explicit operator opt-in |
| **Closes** | G-010 |
| **Depends** | Step 5 |
| **Spec** | E1-S1 (remainder) |
| **Work** | Add flag to `env_defaults.py`; return 422 for invalid combos when flag on |
| **Files** | `backend/env_defaults.py`, `backend/core/audit/scan_types.py`, `backend/controllers/base_controller.py` |
| **Gate** | `pytest tests/test_scan_types.py -q` |

---

### Step 7 — Phase 1: Ledger repository + production DB writes

| | |
|---|---|
| **Goal** | Durable execution rows written during scans |
| **Closes** | G-011, G-018 |
| **Depends** | Step 6 |
| **Spec** | E1-S2, E1-S3 |
| **Work** | Create `ledger_repository.py`; wire `create_or_get_page` / `update_page_state` from orchestrator entry |
| **Files** | `backend/core/audit/coverage/ledger_repository.py` (new), `backend/db/query/scan_execution_queries.py`, `backend/core/audit/orchestrator.py` |
| **Gate** | `pytest tests/test_scan_execution_queries.py tests/test_coverage_ledger.py -q` |

---

### Step 8 — Phase 1: Wire `CoverageLedger` for Deep/Page

| | |
|---|---|
| **Goal** | In-memory ledger tracks discovered/attempted/terminal per URL |
| **Closes** | G-012 |
| **Depends** | Step 7 |
| **Spec** | E1-S3 |
| **Work** | Instantiate `CoverageLedger` in Deep/Page services; record page states during orchestrator run |
| **Files** | `backend/core/audit/coverage/ledger.py`, `deep_scan/service.py`, `page_scan/service.py` |
| **Gate** | `pytest tests/test_coverage_ledger.py -q` |

---

### Step 9 — Phase 1: Wire completeness gates on finish path

| | |
|---|---|
| **Goal** | Deep/Page audits run gate before marking complete |
| **Closes** | G-013, G-014, G-019, G-063 (partial) |
| **Depends** | Step 8 |
| **Spec** | E1-S4 |
| **Work** | Replace URL-count `stamp_runtime_scan_metadata` shortcut with `evaluate_deep_scan_gate` / `evaluate_page_scan_gate` |
| **Files** | `backend/core/audit/coverage/completeness_gate.py`, `coverage/stamp.py`, `deep_scan/service.py`, `page_scan/service.py` |
| **Gate** | `pytest tests/test_completeness_gate.py -q` |

---

### Step 10 — Phase 1: `journeys` + `inventory_seeds` passthrough

| | |
|---|---|
| **Goal** | Request fields reach scan services (execution in Phase 5) |
| **Closes** | G-016 (partial), inventory already partial |
| **Depends** | Step 6 |
| **Spec** | E1-S6 |
| **Work** | Pass `journeys` from request through `ScanRouter` → services; validate bounds |
| **Files** | `scan_router.py`, `analytics_presence_schemas.py`, `deep_scan/service.py` |
| **Gate** | `pytest tests/test_scan_router.py tests/test_scan_types.py -q` |

**Phase 1 exit:** Steps 6–10. Old requests unchanged without flag.

---

### Step 11 — Phase 2: CDP evidence collector

| | |
|---|---|
| **Goal** | Unified network/DOM/beacon collection for CDP page runs |
| **Closes** | G-020 |
| **Depends** | Step 10 |
| **Spec** | E2-S3 |
| **Work** | Implement `cdp_collector.py`; integrate with `cdp_slice/runner.py` |
| **Files** | `backend/core/browser/cdp_collector.py` (new), `cdp_slice/runner.py` |
| **Gate** | Unit tests on fixture pages |

---

### Step 12 — Phase 2: Wire `CdpBrowserSupervisor`

| | |
|---|---|
| **Goal** | Single browser ownership abstraction for audit paths |
| **Closes** | G-023 |
| **Depends** | Step 11 |
| **Spec** | E2-S2 |
| **Work** | Replace direct `NodriverBrowserPool` calls in `cdp_slice` and `cdp_bfs_crawler` with supervisor |
| **Files** | `backend/core/browser/cdp_browser_supervisor.py`, `cdp_slice/runner.py`, `deep_scan/cdp_bfs_crawler.py` |
| **Gate** | `pytest tests/test_cdp_browser_supervisor.py -q` |

---

### Step 13 — Phase 2: Shadow compare harness

| | |
|---|---|
| **Goal** | Prove Playwright vs CDP parity before cutover |
| **Closes** | G-021, G-022 |
| **Depends** | Step 12 |
| **Spec** | E2-S4 / E2-S5 |
| **Work** | Implement `shadow_compare.py`; wire `CDP_SHADOW_MODE`; fixture set |
| **Files** | `backend/core/audit/shadow_compare.py` (new), `backend/core/browser/cdp_config.py`, `tests/test_cdp_shadow_compare.py` |
| **Gate** | Shadow tests pass on agreed fixtures; no user-visible change when flag off |

**Phase 2 exit:** Steps 11–13.

---

### Step 14 — Phase 3: Redis discovery frontier

| | |
|---|---|
| **Goal** | Discovery state survives process restart |
| **Closes** | G-032 |
| **Depends** | Step 13 |
| **Spec** | E3-S2 |
| **Work** | Redis-backed frontier; integrate with `cdp_bfs_crawler.py` |
| **Files** | `backend/core/audit/deep_scan/discovery/bfs_frontier.py` (new), Redis config |
| **Gate** | Frontier survives restart in integration test |

---

### Step 15 — Phase 3: Production CDP BFS + discovery ledger

| | |
|---|---|
| **Goal** | Rendered BFS default for Deep Scan; discovery states in DB |
| **Closes** | G-030, G-031, G-033, G-034, G-035 |
| **Depends** | Step 14 |
| **Spec** | E3-S1, E3-S3, E3-S4 |
| **Work** | Promote BFS from opt-in flag to feature-flagged default; write discovery ledger rows |
| **Files** | `deep_scan/cdp_bfs_crawler.py`, `inventory_reconciler.py`, `ledger_repository.py` |
| **Gate** | `pytest tests/test_deep_scan_cdp_discovery.py -q`; fixture site BFS test |

**Phase 3 exit:** Steps 14–15.

---

### Step 16 — Phase 4: Celery production worker wiring

| | |
|---|---|
| **Goal** | Operators can start audit workers; tasks run outside API process |
| **Closes** | G-040 |
| **Depends** | Step 15 |
| **Spec** | E4-S1 |
| **Work** | Worker startup script/docs; health checks; eager tests → integration tests with Redis |
| **Files** | `core/jobs/audit_celery_app.py`, `audit_tasks.py`, `audit_task_config.py`, `run-audit-worker.bat` (new) |
| **Gate** | `pytest tests/test_audit_tasks_eager.py tests/test_audit_task_config.py -q` |

---

### Step 17 — Phase 4: Real per-page task

| | |
|---|---|
| **Goal** | `scan_page_task` runs actual CDP page audit (not stub) |
| **Closes** | G-042, G-044 |
| **Depends** | Step 16 |
| **Spec** | E4-S3 |
| **Work** | Task input = IDs only; lease → CDP slot → page collection → persist → release |
| **Files** | `audit_tasks.py`, `scan_execution_queries.py`, `cdp_slice/runner.py` |
| **Gate** | Kill-worker retry test; duplicate delivery → one result |

---

### Step 18 — Phase 4: Durable orchestrator cutover

| | |
|---|---|
| **Goal** | `DeepScanService` enqueues Celery work instead of in-process orchestrator |
| **Closes** | G-041, G-043, G-045, G-015 (partial) |
| **Depends** | Step 17 |
| **Spec** | E4-S2, E4-S2A, E4-S4 |
| **Work** | Wire `prepare_durable_deep_scan` → real task dispatch; state machine transitions |
| **Files** | `deep_scan/service.py`, `deep_scan/orchestrator.py`, `state_machine.py`, `scan_router.py` |
| **Gate** | `pytest tests/test_deep_scan_durable_orchestrator.py -q`; restart mid-scan test |

---

### Step 19 — Phase 4: Cancel + progress bridge

| | |
|---|---|
| **Goal** | Live WebSocket progress and reliable cancel across processes |
| **Closes** | G-046, G-047, G-048, G-049 |
| **Depends** | Step 18 |
| **Spec** | E4-S5 |
| **Work** | Redis progress bridge; cancel in DB+Redis; worker cancellation checks |
| **Files** | `core/realtime/audit_progress_bridge.py`, `main.py`, `scheduler.py` |
| **Gate** | `pytest tests/test_audit_progress_bridge.py -q`; cancel stops new leases |

**Phase 4 exit:** Steps 16–19. No stuck RUNNING after forced restart.

---

### Step 20 — Phase 5: CDP interaction parity

| | |
|---|---|
| **Goal** | Forms, CTAs, scroll, frames, popups work on CDP path |
| **Closes** | G-050, G-053, G-054 |
| **Depends** | Step 19 |
| **Spec** | E5-S1, E5-S3, E5-S4 |
| **Work** | Port interaction probes to CDP adapters; evidence correlation |
| **Files** | `core/interaction/*`, `cdp_slice/*` |
| **Gate** | `tests/test_cdp_interaction_parity.py` on fixtures |

---

### Step 21 — Phase 5: Journey runner + safety classifier

| | |
|---|---|
| **Goal** | Bounded journeys execute; skips recorded in ledger |
| **Closes** | G-051, G-052, G-016, G-017, G-055 |
| **Depends** | Step 20 |
| **Spec** | E5-S2, E5-S5 |
| **Work** | Wire `journey_runner.py` to Deep/Page services; safety classifier → interaction DB rows |
| **Files** | `deep_scan/journey_runner.py`, `scan_execution_queries.py` |
| **Gate** | Journey fixture tests; every skip has ledger reason |

**Phase 5 exit:** Steps 20–21.

---

### Step 22 — Phase 6: Runtime ExactValidation wiring

| | |
|---|---|
| **Goal** | Deep/Page run EV before marking complete |
| **Closes** | G-060, G-061 |
| **Depends** | Step 21 |
| **Spec** | E6-S2 |
| **Work** | Call `run_exact_validation_from_runtime` on orchestrator finish; persist `validation_status` |
| **Files** | `aggregation/exact_validation_adapter.py`, `orchestrator.py`, `stamp.py` |
| **Gate** | `pytest tests/test_exact_validation_adapter.py -q` |

---

### Step 23 — Phase 6: Aggregator + full verification spine

| | |
|---|---|
| **Goal** | Deterministic merge from ledger; gate + WS after aggregation |
| **Closes** | G-062, G-064, G-065, G-066, G-026 |
| **Depends** | Step 22 |
| **Spec** | E6-S1, E6-S3, E6-S4 |
| **Work** | Wire `audit_aggregator` from durable ledger; preserve Launch/GTM/AEP engines; emit WS once after gate |
| **Files** | `aggregation/audit_aggregator.py`, `completeness_gate.py`, `websocket_manager.py` |
| **Gate** | `pytest tests/test_audit_aggregator.py -q`; partial scans cannot show "complete" |

**Phase 6 exit:** Steps 22–23. All three scan types have ledger → EV → gate → persist.

---

### Step 24 — Phase 7: Deep Scan results UI

| | |
|---|---|
| **Goal** | Deep Scan UX parity with Tag Scan |
| **Closes** | G-070, G-072, G-075 |
| **Depends** | Step 23 |
| **Spec** | E7-S2, E7-S3 |
| **Work** | `deep-scan-results.ts`, `deep-scan-summary.tsx`; wire in `audit-results-real.tsx`; export block |
| **Files** | `frontend/lib/deep-scan-results.ts`, `frontend/components/deep-scan-summary.tsx`, `audit-export-utils.ts` |
| **Gate** | `frontend` component tests; manual review |

---

### Step 25 — Phase 7: Progress UI + cancel/retry

| | |
|---|---|
| **Goal** | Live page progress from ledger; cancel/retry/partial download |
| **Closes** | G-071, G-073 |
| **Depends** | Step 24 |
| **Spec** | E7-S1, E7-S4 |
| **Work** | Dashboard hooks for ledger progress; cancel/retry API + UI |
| **Files** | `audit-dashboard.tsx`, new hooks, API endpoints |
| **Gate** | Cancel/retry integration tests |

---

### Step 26 — Phase 7: Acceptance benchmarks

| | |
|---|---|
| **Goal** | Prove 50/200/800-page targets (or revised per ADR) |
| **Closes** | G-074, G-076 |
| **Depends** | Step 25 |
| **Spec** | E7-S4, E7-S5 |
| **Work** | Run acceptance sites; store `docs/benchmarks/cdp-deep-scan-*.json` |
| **Files** | `docs/benchmarks/` |
| **Gate** | Benchmarks reviewed; canary enabled |

**Phase 7 exit:** Steps 24–26.

---

### Step 27 — Phase 8: Page Scan CDP pipeline

| | |
|---|---|
| **Goal** | Page Scan uses CDP page executor, not legacy orchestrator |
| **Closes** | G-080, G-081 |
| **Depends** | Step 26 |
| **Spec** | E8-S1 |
| **Work** | Replace `AuditOrchestrator` delegation in `PageScanService` with CDP page tasks (≤5 URLs, no BFS) |
| **Files** | `page_scan/service.py`, `audit_tasks.py` |
| **Gate** | 0 and 6 URLs rejected; 5 URLs run without BFS |

---

### Step 28 — Phase 8: Page Scan UI + journey

| | |
|---|---|
| **Goal** | Per-page coverage UI; optional bounded journey |
| **Closes** | G-082, G-083, G-084, G-085 |
| **Depends** | Step 27 |
| **Spec** | E8-S2, E8-S3, E8-S4 |
| **Work** | `page-scan-results.ts`, `page-scan-summary.tsx`; journey reuse; E2E test |
| **Files** | `frontend/lib/page-scan-results.ts`, `frontend/components/page-scan-summary.tsx` |
| **Gate** | One failed URL → partial; Playwright E2E green |

**Phase 8 exit:** Steps 27–28.

---

### Step 29 — Phase 10: Playwright inventory + staged cutover

| | |
|---|---|
| **Goal** | Migrate heal/proof/quick_scan/validate; soak with flags |
| **Closes** | G-100, G-101, G-105 |
| **Depends** | Step 28 |
| **Spec** | E10-S1, E10-S2 |
| **Work** | Inventory imports; 10% → 50% → 100% cutover flags; monitoring |
| **Files** | Across `backend/core/` |
| **Gate** | Shadow + production parity signed off |

---

### Step 30 — Phase 10: Remove Playwright

| | |
|---|---|
| **Goal** | No Playwright in backend production path |
| **Closes** | G-102, G-103, G-104, G-110, G-111 |
| **Depends** | Step 29 |
| **Spec** | E10-S3 |
| **Work** | Remove deps, pool, obsolete UI; retire `audit-depth-step.tsx` |
| **Files** | `requirements.txt`, `pool.py`, frontend cleanup |
| **Gate** | Full test suite; no Playwright imports in production paths |

**Phase 10 exit:** Step 30. **Program complete.**

---

### Optional — Phase 9 Tag Scan extensions

Can run anytime after Tag Scan TS-7 (no blocker for Deep/Page):

| Step | Closes | Work |
|------|--------|------|
| 9a | G-090 | Tag Scan E2E Playwright UI |
| 9b | G-091 | Golden parser fixtures |
| 9c | G-092 | Authenticated container adapters |
| 9d | G-093 | Tag → Deep compare reports |
| 9e | G-094 | TS-4 v2 field-level validation |

---

## 4. Definition of done (platform)

When **Steps 1–30** are complete (Phase 9 optional):

1. **Deep Scan** uses CDP rendered-BFS + durable Celery workers — not `audit_depth="all"` wrapper.
2. **Page Scan** uses dedicated ≤5 URL CDP path — not legacy orchestrator.
3. **Every scan type** persists coverage ledger + runs completeness gate before complete.
4. **Deep/Page** run runtime ExactValidation with audit-scoped output.
5. **Shadow compare** documented parity before default cutover.
6. **Playwright** removed from backend after monitored soak.
7. **Docs** reflect actual wiring.

---

## 5. Quick reference — step → phase map

| Steps | Phase | Theme |
|-------|-------|-------|
| 1 | X | Doc hygiene |
| 2–5 | 0 | Baselines, ADR, safety |
| 6–10 | 1 | DB ledger, gates, flags |
| 11–13 | 2 | CDP runtime, shadow compare |
| 14–15 | 3 | BFS discovery |
| 16–19 | 4 | Celery durability |
| 20–21 | 5 | Interaction + journeys |
| 22–23 | 6 | EV + aggregation |
| 24–26 | 7 | Deep UI + benchmarks |
| 27–28 | 8 | Page Scan product |
| 29–30 | 10 | Playwright retirement |
| 9a–9e | 9 | Tag extensions (optional) |

---

## 6. Cursor handoff prompt (per step)

```text
Implement Step <N> from docs/v2/CDP_GAP_REGISTER_AND_STEP_BY_STEP.md.
Follow the linked story in docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md.
Use docs/v2/cdp-scan-contract.md for verification terms.
Do not change unrelated scan paths. Run the step gate and stop.
```

---

*Last updated: 2026-07-30 — code-verified against `Acclerator-XDR-Web-App` backend and frontend.*

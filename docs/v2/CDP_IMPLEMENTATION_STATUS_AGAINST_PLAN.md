# CDP Scan Implementation Status Against Plan

> **Source plan:** `docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md`  
> **Assessment basis:** current repository code, tests, and docs  
> **Intent:** show what is completed vs not completed in the codebase, phase by phase

---

## Status Legend

- `DONE IN CODE` — implemented in the repository and wired enough to count as shipped code
- `PARTIAL IN CODE` — meaningful implementation exists, but important plan intent, cutover, tests, or exit-gate proof is still missing
- `PENDING` — still not implemented or clearly not migrated

---

## Executive Summary

The codebase has substantial implementation across all phases. However, when judged against the full implementation plan conservatively, most phases remain `PARTIAL IN CODE` rather than fully closed.

Current best-fit status:

- `Phase 0` — `PARTIAL IN CODE`
- `Phase 1` — `PARTIAL IN CODE`
- `Phase 2` — `PARTIAL IN CODE`
- `Phase 3` — `PARTIAL IN CODE`
- `Phase 4` — `PARTIAL IN CODE`
- `Phase 5` — `PARTIAL IN CODE`
- `Phase 6` — `PARTIAL IN CODE`
- `Phase 7` — `PARTIAL IN CODE`
- `Phase 8` — `PARTIAL IN CODE`
- `Phase 9` — `DONE IN CODE` but not operationally closed
- `Phase 10` — `PENDING`

---

## Phase-by-Phase Status

### Phase 0 — Baseline and Contracts
**Status:** `PARTIAL IN CODE`

What is implemented:
- Benchmark schema helpers exist in `backend/core/audit/benchmarking.py`.
- Baseline/contract docs exist in `docs/benchmarks/README.md`, `docs/benchmarks/playwright-baseline.json`, `docs/cdp-scan-contract.md`, and `docs/cdp-architecture-decision-record.md`.
- Supporting tests exist in `backend/tests/test_audit_benchmarking.py`.

What is not completed:
- The benchmark baseline file is still effectively a placeholder and does not prove captured workload runs.
- Capacity, crash, proxy, and multi-environment benchmark evidence are not closed in code.
- The phase exit gate depends on measured baseline artifacts, not just schema and documentation.

### Phase 1 — Shared Scan and Verification Foundation
**Status:** `PARTIAL IN CODE`

What is implemented:
- Shared scan contract/routing exists in `backend/core/audit/scan_types.py` and `backend/core/audit/scan_router.py`.
- Execution-ledger models and queries exist in `backend/models/scan_execution.py` and `backend/db/query/scan_execution_queries.py`.
- Coverage and completeness logic exists in `backend/core/audit/coverage/ledger.py` and `backend/core/audit/coverage/completeness_gate.py`.
- Supporting tests exist across `backend/tests/test_scan_types.py`, `test_scan_router.py`, `test_scan_execution_models.py`, `test_scan_execution_queries.py`, `test_coverage_ledger.py`, and `test_completeness_gate.py`.

What is not completed:
- The plan-level feature-flag and rollout expectations are not fully represented.
- The broader migration/retention/compatibility coverage described in the phase is only partially evidenced.
- Some planned validation and route regression coverage named in the document is not present as-is.

### Phase 2 — CDP Runtime Foundation
**Status:** `PARTIAL IN CODE`

What is implemented:
- CDP config/runtime helpers exist in `backend/core/browser/cdp_config.py`, `cdp_client.py`, `cdp_browser_supervisor.py`, `cdp_waits.py`, and `cdp_screenshot.py`.
- CDP runtime is exercised through `backend/core/audit/cdp_slice/runner.py`.
- Tests exist for key helpers, including `backend/tests/test_cdp_config.py`, `test_cdp_browser_supervisor.py`, `test_cdp_waits.py`, and `test_cdp_screenshot.py`.

What is not completed:
- Several collector/parity modules described in the plan are not present under the expected names.
- The full CDP parity harness and soak acceptance are not proven from repo state alone.
- The complete environment/config surface described in the plan is still broader than the current implementation.

### Phase 3 — Deep Scan Discovery
**Status:** `PARTIAL IN CODE`

What is implemented:
- Discovery frontier exists in `backend/core/audit/deep_scan/frontier.py`.
- Rendered discovery exists in `backend/core/audit/deep_scan/cdp_bfs_crawler.py`.
- Inventory reconciliation exists in `backend/core/audit/deep_scan/inventory_reconciler.py`.
- Deep Scan wiring exists in `backend/core/audit/deep_scan/service.py`.
- Focused tests exist, including `backend/tests/test_deep_scan_frontier.py`, `test_deep_scan_cdp_discovery.py`, and `test_inventory_reconciler.py`.

What is not completed:
- The fully proven deterministic fixture-site acceptance from the plan is not clearly present.
- The default end-to-end path still contains flag-gated behavior and legacy fallback assumptions.
- Discovery-to-ledger persistence is not fully closed in the exact plan shape.

### Phase 4 — Durable Deep Scan Orchestration
**Status:** `PARTIAL IN CODE`

What is implemented:
- Durable task scaffolding exists in `backend/core/jobs/audit_celery_app.py`, `audit_task_config.py`, and `audit_tasks.py`.
- State machine and page ledger exist in `backend/core/audit/deep_scan/state_machine.py` and `page_ledger.py`.
- Redis progress bridge exists in `backend/core/realtime/audit_progress_bridge.py`.
- Supporting tests exist in `backend/tests/test_audit_tasks_eager.py`, `test_deep_scan_state_machine.py`, `test_deep_scan_page_ledger.py`, `test_deep_scan_durable_orchestrator.py`, and `test_audit_progress_bridge.py`.

What is not completed:
- The production path still retains legacy in-process execution assumptions instead of a full durable cutover.
- Cross-process failure-mode and restart-safe acceptance coverage is still incomplete.
- The phase exit gate requires stronger real-worker proof than the repo currently demonstrates.

### Phase 5 — Deep Scan Interaction and Journey Execution
**Status:** `PARTIAL IN CODE`

What is implemented:
- CDP interaction inventory exists in `backend/core/interaction/cdp/inventory.py`.
- Safety policy exists in `backend/core/interaction/cdp/safety_policy.py`.
- Evidence window logic exists in `backend/core/interaction/cdp/evidence_window.py`.
- Journey schema/runner exist in `backend/models/journey_schemas.py` and `backend/core/audit/deep_scan/journey_runner.py`.
- Supporting helpers exist in `backend/core/interaction/cdp/action_engine.py`, `frame_manager.py`, and `target_manager.py`.
- Tests exist across `backend/tests/test_cdp_interaction_inventory.py`, `test_cdp_safety_policy.py`, `test_cdp_evidence_window.py`, `test_cdp_action_engine.py`, and `test_journey_runner.py`.

What is not completed:
- The action engine is still more of a planning/helper layer than the full execution cutover described in the phase.
- Journey execution is not fully proven as integrated into the default Deep Scan runtime path.
- Plan-level parity acceptance still depends on missing baseline proof from Phase 0.

### Phase 6 — Deep Scan Aggregation and Verification
**Status:** `PARTIAL IN CODE`

What is implemented:
- Aggregation logic exists in `backend/core/audit/aggregation/audit_aggregator.py`.
- ExactValidation adaptation exists in `backend/core/audit/aggregation/exact_validation_adapter.py`.
- Completeness gates exist in `backend/core/audit/coverage/completeness_gate.py`.
- Supporting tests exist in `backend/tests/test_audit_aggregator.py` and `test_exact_validation_adapter.py`.

What is not completed:
- The production Deep/Page runtime path does not appear fully cut over to actually run ExactValidation end-to-end.
- Some current orchestrator paths still stamp validation metadata without full verification execution.
- The phase exit gate requires stronger parity and integration proof than the current codebase shows.

### Phase 7 — Deep Scan UI and Enterprise Hardening
**Status:** `PARTIAL IN CODE`

What is implemented:
- Scan-type UI exists in `frontend/components/ui/scan-type-picker.tsx`, `frontend/components/audit-depth-dialog.tsx`, and `frontend/lib/scan-types.ts`.
- Progress UX exists in `frontend/components/audit-loading.tsx` and `frontend/services/audit-websocket.ts`.
- Coverage summary UI exists in `frontend/components/audit-coverage-summary.tsx` and `frontend/lib/audit-coverage.ts`, and is rendered from `frontend/components/audit-results-real.tsx`.
- Incremental URL cache exists in `backend/core/audit/deep_scan/inventory_cache.py`.
- Focused tests exist in `frontend/tests/lib/scan-types.test.ts`, `frontend/tests/lib/audit-coverage.test.ts`, `frontend/tests/services/audit-websocket.test.ts`, and `backend/tests/test_deep_scan_inventory_cache.py`.

What is not completed:
- The plan’s 50/200/800-page acceptance, canary thresholds, and usability review are operational deliverables, not yet closed in repo evidence.
- The staged rollout wording from early Phase 7 does not exactly match the now-broader enabled UI, because later phases were also implemented.
- The full frontend E2E coverage called out by the plan is not clearly complete.

### Phase 8 — Page Scan
**Status:** `PARTIAL IN CODE`

What is implemented:
- Page Scan routing and validation exist in `backend/core/audit/page_scan/service.py`, `backend/core/audit/scan_types.py`, and `backend/core/audit/scan_router.py`.
- Frontend support exists in `frontend/lib/scan-types.ts` and `frontend/components/audit-depth-dialog.tsx`.
- Tests exist in `backend/tests/test_page_scan_service.py` and `backend/tests/test_scan_router.py`.

What is not completed:
- Page Scan still appears to rely heavily on the legacy orchestrator path instead of a fully distinct validated execution path.
- ExactValidation does not appear fully wired on the production Page Scan runtime path.
- The plan’s five-URL acceptance and E2E proof are not fully closed from code alone.

### Phase 9 — Tag Scan
**Status:** `DONE IN CODE` (but not operationally closed)

What is implemented:
- Tag Scan backend modules exist in `backend/core/audit/tag_scan/`, including discovery, artifact fetch, parsers, mapping, schemas, verification contract, and service.
- Tag Scan routing exists in `backend/core/audit/scan_router.py`.
- Frontend Tag Scan result rendering exists in `frontend/components/tag-scan-summary.tsx` and related result/export helpers.
- Tests are broad, including `backend/tests/test_tag_scan_service.py`, `test_tag_scan_verification_contract.py`, `test_tag_scan_verification_exit_gate.py`, and frontend Tag Scan tests.

What is not completed:
- Operational closure is still separate from code completion.
- Measured rollout/acceptance evidence is not something the repo alone can prove.

### Phase 10 — Full Migration, Cleanup, and Sign-off
**Status:** `PENDING`

What is implemented:
- Some migration support exists indirectly through scan routing and CDP helpers.

What is not completed:
- Backend production Playwright usage still remains in important areas such as `backend/core/audit/orchestrator.py`, `backend/core/audit/engines/*`, `backend/core/quick_scan/*`, `backend/core/validate/*`, and other browser-dependent paths.
- Backend dependency cleanup is not complete.
- Legacy `audit_depth` compatibility still exists and has not been retired.
- Final soak, rollback exercise, and sign-off work are still pending.

---

## Completed vs Not Completed

### Completed in the codebase
- Scan-type routing foundation
- Core CDP browser/config helpers
- Deep Scan discovery scaffolding
- Durable orchestration scaffolding
- CDP interaction inventory/safety/evidence helpers
- Aggregation and coverage summary layers
- Page Scan routed product path
- Tag Scan product path
- Deep Scan UI summary/progress/cache foundations

### Not completed in the codebase
- Full benchmark evidence and baseline capture closure
- Full durable execution cutover for all intended Deep/Page runtime paths
- End-to-end ExactValidation execution on production Deep/Page flows
- Full enterprise acceptance proof for Deep Scan
- Full Page Scan acceptance proof
- Final backend Playwright retirement and migration cleanup

---

## Honest Bottom Line

The repository is much further along than the plan’s built-in tracker suggests, but it is not accurate to mark most phases as fully complete. The implementation is best described as:

- `Phases 0-8:` implemented substantially but still partial against the full plan
- `Phase 9:` complete in code
- `Phase 10:` still pending

If desired, this document can be kept as the current status reference and updated phase by phase as each remaining gap is closed.

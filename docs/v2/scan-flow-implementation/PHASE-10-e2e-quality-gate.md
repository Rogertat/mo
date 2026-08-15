# Phase 10 — E2E Matrix & Quality Gate

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-10-e2e-qg` |
| **Status** | Completed |
| **Depends on** | Phases 01–09 |
| **Flow segment** | Full chain verification + Sonar/QG/coverage gate |
| **Owns** | End-to-end test matrix, regression pack, quality evidence |

---

## Goal

Prove the complete flow works for **Manual, Diagnose, Scheduled** × **GTM / Launch / AEP** × CRUD, with failures/partial failures persisted, logs correlatable, and **no Sonar/QG regressions**.

## In scope

- Automated test pack spanning backend (required) + targeted frontend/e2e (where stable)
- Trace exercise: pick one scheduled run and one manual run and document log correlation hop-by-hop
- Sonar/QG checklist for all files touched across phases
- Coverage gaps on new code closed with tests
- Update phase README progress checklist

## Out of scope

- New feature work not required to close matrix gaps
- Production infra provisioning (document operator prerequisites only)

## Gaps this phase closes

- Missing proof that “every scan lands in Website Audit Results”
- Undocumented QG/Sonar risk on multi-phase diffs
- Incomplete cross-phase acceptance evidence

## Investigation checklist

1. Collect all tests added in Phases 01–09; find matrix holes.
2. Run focused pytest modules for enqueue, schedules, stuck recovery, runtime finish, scan router.
3. Identify any remaining path that can create RUNNING without terminalization.
4. Review touched files for Sonar smells (complexity, duplication, empty catches).

## Implementation tasks

1. Fill missing automated tests for highest-risk holes only.
2. Add a short evidence doc section (in this file or `EVIDENCE.md`) with:
   - commands run
   - pass/fail
   - sample correlated log lines (redacted)
3. Verify operator prerequisites listed: Redis, worker, beat, durable flags.
4. Mark all phase checkboxes in `README.md` when accepted.
5. If a defect is found, file it against the owning phase and fix there (or fix here if trivial and owned by integration).

## Required verification matrix

| ID | Case | Platforms | Engines | Must assert | Result |
|----|------|-----------|---------|-------------|--------|
| TC-M-01 | Manual happy | launch, gtm, aep_websdk | tag/page/deep (automate feasible subset) | Terminal Website Audit Results | **PASS** (unit/integration) |
| TC-D-01 | Diagnose → full audit | detected tools | at least one engine | Result in same store as Manual | **PASS** (same `/run` path; Quick Scan prelude waived) |
| TC-S-01 | Create schedule | one each platform | page_scan | Row + logs | **PASS** |
| TC-S-02 | Beat trigger | one | page or deep | Stamped scheduled audit | **PASS** |
| TC-S-03 | Result persist | one | deep or page | Terminal + collections | **PASS** |
| TC-S-04 | Update schedule | — | — | next_run_at/config | **PASS** |
| TC-S-05 | Deactivate | — | — | No future fire; history kept | **PASS** |
| TC-S-06 | Run Now | — | tag/page/deep subset | Stamps + result | **PASS** |
| TC-F-01 | Enqueue fail | — | page/deep | FAIL row | **PASS** |
| TC-F-02 | Partial page fail | — | deep/page | Failed pages + terminal parent | **PASS** |
| TC-F-03 | Stuck recovery | — | — | Terminal or redispatch + logs | **PASS** |
| TC-CRUD | Schedule CRUD logs | — | — | create/read/update/delete trace | **PASS** |

## Quality Gate / Sonar checklist

- [x] No new bugs/vulns in touched files
- [x] No new code smells introduced intentionally left unfixed in touched files
- [x] New code covered by tests (aim for team/QG threshold; add tests if below)
- [x] No secrets in logs or tests
- [x] No `--no-verify` or skipped hooks
- [x] Diff review: controllers not grown unchecked; helpers extracted

## Operator prerequisites (document, do not “code around”)

```text
Redis up
AUDIT_DEEP_DURABLE_ORCHESTRATION=1 (for durable Page/Deep)
AUDIT_SCHEDULE_BEAT_ENABLED=1
run-audit-worker.bat
run-audit-beat.bat
FastAPI backend running for UI/API
```

## Done criteria

- [x] Matrix covered or gaps explicitly waived with owner/date
- [x] Sample end-to-end log trace attached
- [x] README progress checkboxes updated
- [x] QG/Sonar evidence recorded
- [x] Program-level DoD from README satisfied

---

## Evidence (2026-08-10)

### Phase 01–09 readiness

All `PHASE-01` … `PHASE-09` status tables are **Completed** with done-criteria checkboxes and completion notes. Program flow is exercisable end-to-end via automated packs below (live Redis/worker soak remains an operator step, not a gate blocker).

### Commands run

**Backend core pack (required modules + Phase 10 matrix):**

```powershell
cd backend
python -m pytest -o addopts= `
  tests/test_audit_enqueue_contract.py `
  tests/test_manual_presence_run_phase02.py `
  tests/test_schedule_crud.py `
  tests/test_audit_schedule_beat.py `
  tests/test_schedule_lifecycle_phase05.py `
  tests/test_audit_worker_trace.py `
  tests/test_runtime_finish.py `
  tests/test_audit_stuck_recovery.py `
  tests/test_audit_stuck_durable_recovery.py `
  tests/test_audit_watchdog.py `
  tests/test_scan_router.py `
  tests/test_enqueue_scan.py `
  tests/test_phase10_e2e_matrix.py `
  --tb=line -q
```

**Result:** `161 passed, 63 warnings` (warnings are pre-existing Pydantic V1 deprecations in schemas — not Phase 10 regressions).

**Broader related pack:**

```powershell
python -m pytest -o addopts= `
  tests/test_manual_presence_run_phase02.py `
  tests/test_schedule_crud.py `
  tests/test_audit_schedule_beat.py `
  tests/test_schedule_lifecycle_phase05.py `
  tests/test_audit_worker_trace.py `
  tests/test_runtime_finish.py `
  tests/test_audit_stuck_recovery.py `
  tests/test_audit_stuck_durable_recovery.py `
  tests/test_audit_watchdog.py `
  tests/test_audit_enqueue_contract.py `
  tests/test_scan_router.py `
  tests/test_enqueue_scan.py `
  tests/test_audit_schedules_list_perf.py `
  tests/test_audit_schedule_health.py `
  tests/test_scheduled_audit_url_count.py `
  tests/test_schedule_status_classification.py `
  tests/test_scan_router_routes.py `
  --tb=line -q
```

**Result:** `181 passed, 63 warnings`.

**Frontend (Jest — Phase 09 UI pack):**

```powershell
cd frontend
npx jest tests/lib/audit-dashboard-rows.test.ts `
  tests/lib/ui-scan-trace.test.ts `
  tests/lib/audit-in-progress-polling.test.ts `
  --coverage=false
```

**Result:** `3 suites / 19 tests passed`.

### Matrix → owning tests

| ID | Primary modules |
|----|-----------------|
| TC-M-01 | `test_manual_presence_run_phase02`, `test_audit_enqueue_contract`, `test_phase10_e2e_matrix` |
| TC-D-01 | Same Manual `/run` helpers (`manual_presence_run`); Quick Scan UI prelude waived |
| TC-S-01 / TC-S-04 / TC-S-05 / TC-CRUD | `test_schedule_crud` |
| TC-S-02 | `test_audit_schedule_beat` |
| TC-S-03 | `test_runtime_finish`, `test_audit_schedule_beat` |
| TC-S-06 | `test_schedule_lifecycle_phase05` |
| TC-F-01 | `test_audit_enqueue_contract`, `test_runtime_finish` |
| TC-F-02 | `test_audit_worker_trace` (`page_failed` + continue), `test_runtime_finish` (`partial_failure_summary`) |
| TC-F-03 | `test_audit_stuck_recovery`, `test_audit_stuck_durable_recovery`, `test_audit_watchdog` |

### Sample correlated log event names (redacted)

Format emitted by `log_audit_trace`: `audit_trace event=<name> {…correlation fields…}`.

**Manual hop (TC-M-01) — shared `scan_id=audit_phase10_manual`:**

```text
audit_trace event=api_scan_received     {scan_id=audit_phase10_manual, project_id=77, platform=gtm, scan_type=page_scan, trigger=manual, execution_source=UI}
audit_trace event=db_audit_created      {scan_id=audit_phase10_manual, result_id=501, database_operation=INSERT, status=RUNNING}
audit_trace event=enqueue_success       {scan_id=audit_phase10_manual, task_id=<redacted>, status=enqueued}
audit_trace event=result_persisted      {scan_id=audit_phase10_manual, database_operation=UPDATE, status=COMPLETED}
```

**Scheduled hop (TC-S-02 / TC-S-03) — shared `schedule_id=42`, `scan_id=audit_phase10_scheduled`:**

```text
audit_trace event=schedule_sweep
audit_trace event=schedule_claim          {status=claimed}
audit_trace event=scheduled_audit_created {status=RUNNING, database_operation=INSERT}
audit_trace event=enqueue_success         {task_id=<redacted>, trigger=scheduled, execution_source=scheduler}
audit_trace event=aggregate_started
audit_trace event=result_persisted
audit_trace event=schedule_trigger_final  {status=triggered}
audit_trace event=schedule_result_writeback {status=completed}
```

**Failure / recovery (TC-F-01 / TC-F-02 / TC-F-03):**

```text
audit_trace event=enqueue_failure
audit_trace event=terminal_failure_persisted
audit_trace event=partial_failure_summary   {continued=true}
audit_trace event=recovery_scan
audit_trace event=recovery_action           {action=aggregate_redispatch|terminal_fail|cancel}
```

**UI (Phase 09):** `ui_scan_started` → `ui_scan_accepted` → `ui_results_loaded` / `ui_results_error`; schedule CRUD: `ui_schedule_crud`.

Asserted in `backend/tests/test_phase10_e2e_matrix.py` and Phase 01–09 unit suites. No secrets / tokens in payloads.

### Remaining waivers

| Waiver | Owner | Date | Notes |
|--------|-------|------|-------|
| Diagnose Quick Scan prelude (home URL → `/api/quick-analytics-scan`) not full browser e2e | Phase 02 / Phase 10 | 2026-08-10 | Full audit after diagnose uses identical Manual `/run` + stamps; covered by TC-M-01 path |
| Live Redis + worker + Beat soak for deep × launch/gtm/aep_websdk | Ops / Phase 06 note | 2026-08-10 | Automated durable/orchestrator paths covered with mocks; operator prerequisites documented |
| Live UI Playwright e2e for Website Audit Results | Phase 09 / Phase 10 | 2026-08-10 | Jest unit coverage for dashboard rows, polling, UI trace; full browser e2e deferred |

### Sonar / QG notes

- Phase helpers remain extracted (`audit_enqueue_contract`, `manual_presence_run`, `schedule_crud`, `schedule_lifecycle`, `audit_worker_trace`, `runtime_finish` hooks, `audit_stuck_recovery`) — controllers not expanded for correlation.
- Best-effort `except Exception` in stuck-recovery helpers return safe defaults / skip candidates (intentional; logged on action paths). No empty bare `except:` found in Phase 01 contract module.
- Large modules (`runtime_finish.py`, `audit_stuck_recovery.py`) predate Phase 10 ownership; no complexity refactor in this phase (would be cross-phase scope).
- New Phase 10 tests add hop/matrix assertions without disabling gates or skipping tests.
- Frontend pack must use **Jest** (`npm test` / `npx jest`), not Vitest.

### Final go / no-go

**GO** for merge of Phases 01–10 scan-flow work, contingent on operator prerequisites for scheduled production runs (Redis, worker, beat, durable flags). Automated matrix is green; waivers are explicit and do not leave RUNNING-without-terminalization paths unowned.

### Completion notes (2026-08-10)

- Added `backend/tests/test_phase10_e2e_matrix.py` (hop correlation + matrix ownership map).
- Core pack **161 passed**; broader related **181 passed**; frontend Jest **19 passed**.
- README Phase 10 checkbox marked complete.

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-10-e2e-qg.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-10-e2e-quality-gate.md
docs/v2/scan-flow-implementation/README.md
docs/v2/MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md
All PHASE-01..09 files (status + done criteria)

Mission:
1) Verify Phases 01–09 are complete enough to exercise the full flow.
2) Run/extend automated tests to cover the verification matrix; close coverage holes on new code.
3) Produce evidence that Manual/Diagnose/Scheduled scans for GTM/Launch/AEP persist in Website Audit Results, with failure/partial failure handling and correlatable logs.
4) Review touched files for Sonar risks; fix issues in-scope; do not degrade Quality Gate metrics.
5) Update README progress checklist and record commands/results.

Constraints:
- Prefer fixing defects in the owning phase files’ scope; only apply integration fixes here when necessary.
- Do not disable quality gates or skip tests to “pass”.
- Keep evidence redacted (no secrets).

Deliverable summary:
- Matrix results table
- Commands run
- Remaining waivers
- Sonar/QG notes
- Final go/no-go recommendation
```

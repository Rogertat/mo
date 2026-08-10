# Phase 01 — Correlation Logging & Enqueue Contract

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-01-foundation` |
| **Status** | Completed |
| **Depends on** | None |
| **Flow segment** | Shared foundation used by all later hops |
| **Owns** | Shared helpers, stamp contract, logging schema |

---

## Goal

Create one shared **correlation / technical_details stamp contract** and **enqueue-or-fail** helper so Manual, Diagnose, Run Now, and Scheduled paths use the same fields and never leave a `RUNNING` audit without a worker or a terminal failure.

## In scope

- Shared structured log helper (or thin wrapper around existing `AuditLogger` / logging config)
- Canonical `technical_details` keys: `scheduled`, `schedule_id`, `enqueue_trigger`, `celery_task_id`, `scan_type`, `platforms`, `durable_orchestration`
- Shared enqueue helper used by Manual and Scheduled paths (`TRIGGER_MANUAL` / `TRIGGER_SCHEDULED` / `TRIGGER_RUN_NOW`)
- Unit tests for stamp + enqueue-or-fail behavior
- Document field dictionary for later phases

## Out of scope

- UI changes
- Beat claim logic
- Aggregate / finish spine behavior (Phase 07)
- Platform-specific scanner logic (Phase 06)

## Gaps this phase closes

- Fragmented stamps across Manual vs Scheduled
- Empty `celery_task_id` treated as success
- No single place to add correlation logs

## Investigation checklist

1. Read `backend/core/jobs/enqueue_scan.py`, `backend/core/audit/scheduler.py` (`try_enqueue_durable_scheduled_scan`), `backend/controllers/base_controller.py` (`_schedule_presence_platform_audit`).
2. Read `backend/core/audit/logger.py`, `backend/monitoring/logging_config.py`.
3. List every writer of `technical_details` related to enqueue.
4. Identify duplication between Manual durable-fail and Scheduled durable-fail.

## Implementation tasks

1. Add a small shared module (preferred under `backend/core/jobs/` or `backend/core/audit/`) for:
   - `build_audit_trace_context(...)`
   - `stamp_enqueue_technical_details(...)`
   - `enqueue_or_persist_failure(...)` wrapping `enqueue_scan_work` + `persist_terminal_audit_failure`
2. Wire Manual and Scheduled call sites to use the shared helper **without** changing product behavior except safer fail-closed on empty task id.
3. Emit structured logs at: enqueue attempt, enqueue success, enqueue blocked/failed, terminal failure persist.
4. Keep public API routes unchanged.

## Required logs

| Event | Must include |
|-------|--------------|
| enqueue_attempt | `project_id`, `audit_session_id`, `audit_id`, `schedule_id?`, `platform`, `scan_type`, `execution_source`, `operation=create` |
| enqueue_success | above + `task_id`, `status=queued`, `database_operation=UPDATE` (if tech stamped) |
| enqueue_failure | above + `error`, `status=failed`, `result_id` |
| terminal_failure_persisted | `result_id`, `status=FAIL`, `database_operation=UPDATE` |

## Tests

- Unit: empty task id → failure path, not success
- Unit: `TRIGGER_MANUAL` / `TRIGGER_SCHEDULED` / `TRIGGER_RUN_NOW` stamps differ correctly
- Unit: helper logs include required keys (assert via mock logger or captured records)
- Existing: `backend/tests/test_enqueue_scan.py`, schedule beat enqueue tests still pass

## Sonar / Quality Gate

- No duplicated large blocks — extract helpers instead of copy-paste
- No overly complex functions (split if cognitive complexity rises)
- Add/adjust unit tests so new code is covered
- No hardcoded secrets; no broad `except Exception` without log + re-raise/terminal fail

## Done criteria

- [x] One shared enqueue-or-fail path used (or clearly prepared) for Manual + Scheduled
- [x] Empty `celery_task_id` cannot be treated as success
- [x] Field dictionary documented in this folder or module docstring
- [x] Tests green; no new Sonar issues in touched files

### Completion notes (2026-08-10)

- Added `backend/core/jobs/audit_enqueue_contract.py` + `PHASE-01-FIELD-DICTIONARY.md`
- Wired Manual (`_schedule_presence_platform_audit`) and Scheduled (`try_enqueue_durable_scheduled_scan`)
- `enqueue_scan.py` returns `ok=False` when task id empty
- Tests: `test_audit_enqueue_contract.py` + existing enqueue/beat/router — 58 passed

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-01-foundation.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/scan-flow-implementation/README.md
docs/v2/MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md

Mission:
1) Investigate current enqueue + technical_details stamping for Manual and Scheduled scans.
2) Implement a shared correlation/stamp + enqueue-or-fail contract.
3) Add structured logs for enqueue attempt/success/failure and terminal failure persist.
4) Add/adjust unit tests; ensure empty celery_task_id cannot succeed.
5) Introduce zero new SonarQube issues; do not degrade Quality Gate (bugs, vulnerabilities, coverage on new code).

Constraints:
- Do not change UI.
- Do not redesign Beat claim or aggregate finish in this phase.
- Prefer extending audit_session_id + technical_details; do not invent a second ID system.
- Keep diffs minimal and scoped to this phase.

Deliverable summary when done:
- Files changed
- Behavior changes
- Tests run + results
- Log events added
- Any follow-ups for later phases
```

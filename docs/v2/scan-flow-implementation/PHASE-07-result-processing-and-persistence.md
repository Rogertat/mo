# Phase 07 — Result Processing → Website Audit Results

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-07-result-persistence` |
| **Status** | Completed |
| **Depends on** | Phase 01, Phase 06 |
| **Flow segment** | Result processing → DB terminal persist → Website Audit Results |
| **Owns** | Aggregate/finish spine, terminal PASS/WARN/FAIL persistence, failure persistence |

---

## Goal

Every scan that starts must end as a **terminal, queryable Website Audit Results** row. Result processing must log DB writes and preserve correlation; full failures and partial failures must not vanish.

## In scope

- `audit.aggregate_scan`
- `backend/core/audit/aggregation/runtime_finish.py` (`apply_terminal_audit_fields`, `persist_terminal_audit_failure`)
- Page collection → parent audit rollup
- Completeness gate interactions that could leave RUNNING
- Structured logs for result create/update

## Out of scope

- Stuck recovery policy beyond ensuring aggregate always attempted (Phase 08)
- UI polling (Phase 09)
- Schedule writeback (Phase 05 owns schedule `last_status`; this phase may expose a hook)

## Gaps this phase closes

- Aggregate never run → parent stuck RUNNING with possible page rows
- Failure paths that update logs but not Website Audit Results
- Missing `result_id` / `completed_at` logs on terminal write

## Investigation checklist

1. Trace all callers of `persist_terminal_audit_failure` and terminal apply helpers.
2. Confirm aggregate is always enqueued after page work for durable Page/Deep.
3. Check completeness gate: can it leave non-terminal status unintentionally?
4. Verify Manual, Scheduled, Run Now all hit the same finish spine.

## Implementation tasks

1. Log aggregate start/end with correlation + counts.
2. On terminal persist: log `database_operation=UPDATE`, `result_id`, `status`, `completed_at`, `error?`.
3. Guarantee enqueue-failure and runtime-failure use the same terminal persist helper.
4. Partial failure: parent status reflects mixed results; failed pages remain in collections/scenarios.
5. If aggregate cannot run, persist terminal FAIL with reason (do not leave forever RUNNING from this path).
6. Provide/consume schedule writeback hook if Phase 05 expects it (coordinate; do not duplicate).

## Required logs

| Event | Fields |
|-------|--------|
| aggregate_started | scan_id, task_id, project_id, platform, scan_type, schedule_id? |
| result_persisted | result_id, status, database_operation=UPDATE, completed_at, total/failed/passed counts |
| terminal_failure_persisted | result_id, status=FAIL, error, phase, schedule_id? |
| partial_failure_summary | failed_page_count, continued=true, result_id |

## Tests

- `test_runtime_finish` extended for logging/stamps if needed
- Failure persist leaves queryable FAIL row
- Partial page failures still produce terminal parent
- Aggregate missing inputs → terminal fail, not silent RUNNING
- Existing pipeline/aggregation tests pass

## Sonar / Quality Gate

- Centralize terminal persist; avoid copy-paste FAIL writers
- High coverage on new failure branches
- No sensitive evidence dumped wholesale into application logs

## Done criteria

- [x] All finish paths write terminal Website Audit Results
- [x] Partial and full failures persisted + logged
- [x] Aggregate hop fully traceable
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

- Centralized terminal logging + Phase 05 schedule writeback via `after_terminal_persist` / `maybe_writeback_schedule_on_terminal`
- Aggregate fail-closed: `_fail_closed_aggregate_terminal` → `persist_terminal_audit_failure` when finish/fallback cannot persist
- `abort_durable_run` now uses shared `persist_terminal_audit_failure`
- Logs: `aggregate_started`, `result_persisted`, `terminal_failure_persisted`, `partial_failure_summary`
- Tests: `test_runtime_finish.py` (+ eager aggregate smoke) — green with `-o addopts=`

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-07-result-persistence.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-07-result-processing-and-persistence.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/scan-flow-implementation/PHASE-06-celery-scan-execution.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate aggregate/finish spine and all terminal persistence paths.
2) Ensure every scan ends in a terminal Website Audit Results row.
3) Add structured logs for aggregate and DB result writes.
4) Handle full failure and partial failure without losing the parent audit row.
5) Test; zero new Sonar issues; protect Quality Gate.

Constraints:
- Coordinate schedule writeback with Phase 05 (single helper if both touch it).
- Do not change UI list rendering (Phase 09).
- Prefer one terminal-persist API for all execution sources.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```

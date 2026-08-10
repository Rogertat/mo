# Phase 08 — Failure Handling & Stuck Recovery

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-08-failure-stuck` |
| **Status** | Completed |
| **Depends on** | Phase 05, Phase 07 |
| **Flow segment** | Watchdog / stuck recovery / failure visibility |
| **Owns** | Stuck RUNNING recovery, watchdog aggregate redispatch, recoverable schedule retries |

---

## Goal

Scans that get stuck (`RUNNING`, no progress) or fail partially/fully must be **recovered or terminalized**, logged, and still visible in Website Audit Results. Scheduled and Run Now stamped audits must be included in recovery predicates.

## In scope

- `recover_stuck_scheduled_audits_sync`
- Durable watchdog (`audit.watchdog`) aggregate redispatch / deadlines
- Inclusion of `enqueue_trigger=run_now` (and `scheduled`) in recovery rules as designed in Phase 05
- Logging for recovery actions and skipped candidates
- Guards against infinite retry loops

## Out of scope

- Changing happy-path scan algorithms
- UI except ensuring recovered FAIL rows appear (Phase 09 verifies)

## Gaps this phase closes

- Recovery ignores audits missing `scheduled`/`schedule_id` (Run Now gap)
- Stuck RUNNING with page data but no aggregate
- Insufficient recovery logging

## Investigation checklist

1. Read `recover_stuck_scheduled_audits_sync`, `audit_stuck_recovery`, `audit_watchdog`.
2. List all statuses that mean “terminal” vs “in flight”.
3. Confirm deep discovery phase-aware skips still work (do not kill healthy discovery).
4. Align with Phase 05 once-lifecycle and Run Now stamps.

## Implementation tasks

1. Expand recovery predicates to include Run Now / agreed stamp set.
2. If pages exist but parent RUNNING past threshold → enqueue aggregate or terminalize with reason.
3. Log every recover/skip with reason codes.
4. Cap retries; persist terminal FAIL when retries exhausted.
5. Ensure historical results remain after schedule deactivate during recovery.

## Required logs

| Event | Fields |
|-------|--------|
| recovery_scan | execution_source=scheduler\|Celery, candidates_count |
| recovery_skip | scan_id, reason, schedule_id? |
| recovery_action | scan_id, action=cancel\|aggregate_redispatch\|terminal_fail\|reactivate_schedule, status |
| recovery_exhausted | scan_id, error, result_id, status=FAIL |

## Tests

- Existing `test_audit_stuck_recovery.py` extended for Run Now stamps
- Watchdog redispatch cases
- Retry cap prevents loops
- Healthy deep discovery not cancelled early

## Sonar / Quality Gate

- Keep recovery functions readable; use reason enums/constants
- Strong unit coverage (this code is easy to regress)
- No dangerous mass-updates without limits

## Done criteria

- [x] Stuck audits become terminal or re-dispatched with logs
- [x] Run Now + Scheduled covered by recovery policy
- [x] No infinite retry
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

**Eligibility**
- `is_schedule_linked_for_recovery`: `scheduled=True` + `schedule_id`, **or** `enqueue_trigger` in (`scheduled`, `run_now`) + `schedule_id`

**Aggregate stuck**
- `recover_stuck_awaiting_aggregate_sync` (watchdog): drained ledger + page progress + still RUNNING → `aggregate_redispatch` (cap `AUDIT_AGGREGATE_REDISPATCH_MAX`, default 2) then `persist_terminal_audit_failure`
- `maybe_dispatch_aggregate(..., force=True)` clears aggregate-dispatched flag for redispatch

**Retry caps**
- Schedule stuck: one `retry_due_to_stuck_audit` re-arm per schedule
- Aggregate redispatches capped
- Once `trigger_failed` re-arms capped (`AUDIT_ONCE_TRIGGER_FAILED_MAX_REARMS`, default 3) → `trigger_failed_exhausted`

**Deep discovery**
- Phase-aware skips preserved (`SKIP_PHASE_PROTECTED` / discovery budget)

**Never deletes** Website Audit Results during recovery.

**Files**
- `backend/core/jobs/audit_stuck_recovery.py` — reason codes, logs, aggregate recovery
- `backend/core/jobs/audit_tasks.py` — scheduled/Run Now recovery + structured logs
- `backend/core/jobs/audit_watchdog.py` — force aggregate + wire awaiting-aggregate recovery
- `backend/core/audit/deep_scan/page_ledger.py` — `clear_aggregate_dispatched`
- `backend/core/audit/schedule_lifecycle.py` / `scheduler.py` — once trigger_failed re-arm cap
- Tests: `test_audit_stuck_recovery.py`, `test_audit_stuck_durable_recovery.py`, `test_audit_watchdog.py`, `test_schedule_lifecycle_phase05.py`

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-08-failure-stuck.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-08-failure-stuck-recovery.md
docs/v2/scan-flow-implementation/PHASE-05-run-now-and-schedule-lifecycle.md
docs/v2/scan-flow-implementation/PHASE-07-result-processing-and-persistence.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate stuck recovery and watchdog paths.
2) Include Run Now/scheduled stamps per Phase 05 design; fix stuck RUNNING → aggregate or terminal FAIL.
3) Add structured recovery logs with skip/action reason codes; enforce retry caps.
4) Preserve deep discovery phase-aware behavior.
5) Test thoroughly; zero new Sonar issues; protect Quality Gate.

Constraints:
- Do not weaken happy-path performance with overly aggressive cancellation.
- Never delete Website Audit Results during recovery.
- Coordinate constants/stamps with Phases 05 and 07.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```

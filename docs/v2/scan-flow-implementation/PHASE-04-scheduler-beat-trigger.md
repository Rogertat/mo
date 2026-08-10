# Phase 04 — Scheduler Beat Trigger → Celery/Redis

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-04-beat-trigger` |
| **Status** | Completed |
| **Depends on** | Phase 01, Phase 03 |
| **Flow segment** | Scheduler → claim → DB audit create → Celery/Redis enqueue |
| **Owns** | Due sweep, claim, `_start_scheduled_audit`, scheduled enqueue stamps |

---

## Goal

When a schedule is due, Beat (or optional API loop) must **claim once**, create a Website Audit Results `RUNNING` row stamped with `scheduled=True` + `schedule_id`, enqueue durable work (or terminal-fail), and log the entire trigger hop.

## In scope

- `process_due_schedules_once_sync`, `_try_claim_due_schedule`, `_start_scheduled_audit`
- `audit.sweep_due_schedules` task wiring / logs
- `try_enqueue_durable_scheduled_scan` using Phase 01 helper
- Schedule `last_status` / `last_audit_session_id` on trigger success/failure
- Health log clarity when Beat/workers missing (detect + log, not silent)

## Out of scope

- Once-schedule deactivate timing redesign beyond what’s needed for safe trigger (full lifecycle in Phase 05)
- Page/Deep crawler internals (Phase 06)
- Aggregate finish (Phase 07)

## Gaps this phase closes

- Weak/missing logs at claim and trigger
- Inconsistent stamps vs Manual path
- Trigger success recorded without verifying task id

## Investigation checklist

1. Read `backend/core/audit/scheduler.py`, `backend/core/jobs/audit_tasks.py` (`sweep_due_schedules_task`).
2. Read `AUDIT_SCHEDULER_CELERY_REDIS.md` and env flags.
3. Confirm CAS claim prevents double-fire.
4. Confirm Page/Deep do not fall back in-process when durable ON.

## Implementation tasks

1. Log: sweep start, due count, claim success/fail, audit INSERT, enqueue success/fail, schedule status update.
2. Use Phase 01 helper for durable enqueue-or-fail.
3. On success: `last_status=triggered`, set `last_audit_session_id`, stamp `celery_task_id` on audit.
4. On enqueue fail: presence-audit terminal FAIL + schedule `last_status=trigger_failed` (or equivalent), with error logged.
5. Ensure `execution_source=scheduler` / `enqueue_trigger=scheduled` everywhere on this path.

## Required logs

| Event | Fields |
|-------|--------|
| schedule_sweep | execution_source=scheduler, status, due_count |
| schedule_claim | schedule_id, operation=update, status=claimed\|skipped, database_operation=UPDATE |
| scheduled_audit_created | schedule_id, audit_session_id, audit_id, status=RUNNING, database_operation=INSERT |
| enqueue_* | Phase 01 fields + schedule_id |
| schedule_trigger_final | schedule_id, last_status, audit_session_id, error? |

## Tests

- Existing `test_audit_schedule_beat.py` updated for new helper
- Claim CAS: concurrent claim only one winner (unit/simulated)
- Enqueue fail → FAIL audit + trigger_failed schedule status
- Successful trigger stamps `scheduled` + `schedule_id` + `celery_task_id`

## Sonar / Quality Gate

- Keep sweep function complexity controlled
- Cover failure branches
- No blocking network calls inside claim transaction beyond existing patterns

## Done criteria

- [x] Due schedules create stamped Website Audit Results rows
- [x] Empty/failed enqueue cannot leave unowned RUNNING without terminal fail
- [x] Trigger hop fully logged
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

- Structured logs: `schedule_sweep`, `schedule_claim`, `scheduled_audit_created`, `schedule_trigger_final` (+ Phase 01 `enqueue_*`)
- `_start_scheduled_audit` returns `{ok, audit_session_id, ...}`; sweep sets `triggered` vs `trigger_failed` from `ok`
- Create-time stamps: `scheduled`, `schedule_id`, `enqueue_trigger=scheduled`; legacy null `scan_type` marked `legacy_null_scan_type` and allowed in-process
- Page/Deep/Tag (durable on, no tag in-process hatch) never silent in-process fallback
- Tests: `test_audit_schedule_beat.py` + `test_scan_router.py` + `test_audit_enqueue_contract.py` — 58 passed

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-04-beat-trigger.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-04-scheduler-beat-trigger.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate Beat/API sweep → claim → _start_scheduled_audit → Celery enqueue.
2) Wire Phase 01 helper; add structured logs across sweep/claim/create/enqueue/final schedule status.
3) Guarantee scheduled audits are stamped (scheduled, schedule_id, enqueue_trigger) and persisted in Website Audit Results even on enqueue failure (terminal FAIL).
4) Test claim and failure paths; keep Sonar/QG clean.

Constraints:
- Do not rewrite crawlers or UI.
- Page/Deep must not silently fall back in-process when durable orchestration is on.
- Minimal, focused diffs.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```

# Phase 05 — Run Now & Schedule Lifecycle

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-05-run-now-lifecycle` |
| **Status** | Completed |
| **Depends on** | Phase 01, 02, 04 |
| **Flow segment** | Run Now path + schedule lifecycle / status writeback |
| **Owns** | `run_audit_schedule_now`, once-schedule claim timing, schedule completion status |

---

## Goal

Align **Run Now** with the scheduled correlation contract; fix **once-schedule deactivate-before-success**; write schedule **completion/failure** status when audits terminate.

## In scope

- `POST /api/audit-schedules/{id}/run-now`
- Stamp `schedule_id`, `scheduled` (or `enqueue_trigger=run_now`), recovery visibility
- Multi-platform response → correct `last_audit_session_id` linking
- Once schedule: deactivate only after successful trigger **or** auto-reactivate on `trigger_failed` with retry guard
- Hook or callback for terminal audit → update schedule `last_status` (`completed` / `failed`)
- Structured logs for Run Now and lifecycle transitions

## Out of scope

- Full stuck-RUNNING recovery heuristics (Phase 08) beyond making Run Now recoverable
- UI redesign

## Gaps this phase closes

- Run Now uses Manual enqueue without schedule stamps (P0)
- Multi-platform Run Now session linking fragile (P0)
- Once schedules deactivated on claim before success (P0)
- Schedule row not updated on scan completion (P2)

## Investigation checklist

1. Read `run_audit_schedule_now` and `MultiPlatformAuditResponse` shape.
2. Read `_try_claim_due_schedule` once-deactivate behavior.
3. Find terminal finish points (`runtime_finish`, `aggregate_scan`) for writeback hook.
4. Confirm stuck recovery predicates for `scheduled` + `schedule_id`.

## Implementation tasks

1. Change Run Now to enqueue with `TRIGGER_RUN_NOW` + `schedule_id` stamps (reuse Phase 01/02 helpers; do not pretend it is pure Manual).
2. Resolve session id for single- and multi-platform responses before updating schedule.
3. Fix once-lifecycle:
   - Option A: keep active until trigger success, then deactivate
   - Option B: on `trigger_failed`, reactivate once with logged reason
   - Prefer A if simpler and race-safe; document choice
4. On terminal audit finish for stamped schedule runs, update `last_status` + timestamps.
5. Logs for run_now_request, stamps, link session, lifecycle transitions.

## Required logs

| Event | Fields |
|-------|--------|
| run_now_received | schedule_id, project_id, operation=create, execution_source=UI |
| run_now_audit_linked | schedule_id, audit_session_id / audit_group_id, result_id |
| schedule_lifecycle | schedule_id, from_status, to_status, database_operation=UPDATE, error? |
| schedule_result_writeback | schedule_id, audit_session_id, status=completed\|failed, completed_at |

## Tests

- Run Now stamps `schedule_id` + `enqueue_trigger=run_now`
- Run Now multi-platform links a valid session/group
- Once schedule trigger_failed does not permanently strand without recovery path
- Terminal PASS/FAIL updates schedule `last_status`
- Stuck recovery can see Run Now audits if product requires (document if Run Now intentionally uses `run_now` and recovery includes it)

## Sonar / Quality Gate

- Avoid duplicating finish writeback — single helper
- Cover multi-platform branch
- No race-prone non-atomic updates without documented CAS/guard

## Done criteria

- [x] Run Now fully correlatable to schedule
- [x] Once-schedule failure does not silently strand
- [x] Schedule status reflects terminal scan outcome
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

**Once-lifecycle strategy: Option A**
- Claim advances `next_run_at` (CAS) but does **not** set `is_active=False`
- On trigger success: deactivate once schedules
- On `trigger_failed`: restore `next_run_at=utc_now()`, keep/reactivate so Beat can retry

**Run Now / stuck recovery**
- Stamps `scheduled=True` + `schedule_id` + `enqueue_trigger=run_now` at create time
- Stuck recovery (keys on `technical_details.scheduled` + `schedule_id`) can see Run Now audits

**Files**
- `backend/core/audit/schedule_lifecycle.py` — link resolver, once lifecycle, writeback (+ Phase 07 alias `writeback_schedule_on_terminal`)
- `manual_presence_run.py` — optional `trigger` / `schedule_id` on create stamps
- `base_controller.py` — `_execute_presence_audit_run`, Run Now correlation + multi-platform link
- `scheduler.py` — Option A claim + finalize lifecycle
- `runtime_finish.py` — passes `audit` into Phase 05 writeback hook
- Tests: `test_schedule_lifecycle_phase05.py`

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-05-run-now-lifecycle.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-05-run-now-and-schedule-lifecycle.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/scan-flow-implementation/PHASE-04-scheduler-beat-trigger.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Fix Run Now so it stamps schedule correlation and uses TRIGGER_RUN_NOW / shared enqueue helper.
2) Fix multi-platform last_audit_session_id linking.
3) Fix once-schedule deactivate-before-success lifecycle.
4) Write schedule last_status on terminal audit completion/failure.
5) Add structured logs + tests; zero new Sonar issues; protect Quality Gate.

Constraints:
- Reuse Phase 01 helpers.
- Do not rework crawlers.
- Choose one clear once-lifecycle strategy and document choice in the PR/summary.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```

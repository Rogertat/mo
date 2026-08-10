# Phase 01 — Correlation Field Dictionary

Shared module: `backend/core/jobs/audit_enqueue_contract.py`

| Field | Meaning | Where set |
|-------|---------|-----------|
| `project_id` | Owning project | Request / schedule / audit row |
| `schedule_id` | `audit_schedules.id` | Scheduled + Run Now |
| `scan_id` | `audit_session_id` | All scan paths |
| `audit_id` / `result_id` | Website Audit Results PK | DB row id |
| `task_id` | Celery task id | Durable enqueue success |
| `platform` | `launch` \| `gtm` \| `aep_websdk` | Request / adapters |
| `scan_type` | Engine: `tag_scan` \| `page_scan` \| `deep_scan` | Request / schedule |
| `trigger` / `enqueue_trigger` | `manual` \| `scheduled` \| `run_now` | Enqueue contract |
| `execution_source` | `UI` \| `scheduler` \| `Celery` | Workers always use `Celery` |
| `operation` | `create` \| `read` \| `update` \| `delete` | CRUD / enqueue logs |
| `status` | Lifecycle / outcome | Logs + `overall_status` |
| `started_at` / `completed_at` | ISO timestamps | Enqueue / worker span |
| `page_url` / `page_status` | Page worker lifecycle | Phase 06 `scan_page` |
| `error` | Failure reason | Enqueue / terminal fail / page fail |
| `database_operation` | `INSERT` \| `UPDATE` \| … | Persistence logs |
| `durable_orchestration` | Durable Celery path flag | `technical_details` |
| `scheduled` | Beat / schedule-linked run | `technical_details` |

## Log events (Phase 01)

| Event | When |
|-------|------|
| `enqueue_attempt` | Before `enqueue_scan_work` |
| `enqueue_success` | Non-empty `celery_task_id` |
| `enqueue_failure` | Blocked / skip / empty task id / failed |
| `enqueue_fallback` | Durable off / legacy — caller may in-process |
| `terminal_failure_persisted` | Website Audit Results marked FAIL |

## Log events (Phase 02 — Manual / Diagnose `/run`)

| Event | When |
|-------|------|
| `ui_scan_request` / `ui_scan_request_ack` | Frontend `startAnalyticsPresenceAudit` (console) |
| `api_scan_received` | Start of `run_analytics_presence_audit` |
| `validation_result` | Manual validate ok / rejected (`status`, `error?`) |
| `db_audit_created` | After Website Audit Results INSERT (`database_operation=INSERT`) |

Module: `backend/core/audit/manual_presence_run.py`

Create-time `technical_details` always include `scan_type` (when set), `platforms`, `enqueue_trigger=manual`.

## Log events (Phase 03 — schedule CRUD)

| Event | When |
|-------|------|
| `schedule_create` | `INSERT` into `audit_schedules` |
| `schedule_read` | List request (request-level, not per row) |
| `schedule_update` | Non-deactivate `UPDATE` |
| `schedule_deactivate` | Soft-delete (`is_active=false` via PUT or DELETE) |

Module: `backend/core/audit/schedule_crud.py` (uses `build_audit_trace_context` / `log_audit_trace`).

## Log events (Phase 04 — Beat / schedule trigger)

| Event | When |
|-------|------|
| `schedule_sweep` | Due-schedule sweep start/end (`due_count`, triggered/failed) |
| `schedule_claim` | CAS claim outcome (`claimed` \| `skipped`) |
| `scheduled_audit_created` | Website Audit Results `INSERT` (`RUNNING`) |
| `enqueue_*` | Phase 01 enqueue attempt/success/failure/fallback |
| `schedule_trigger_final` | Schedule `last_status` writeback (`triggered` \| `trigger_failed`) |

Module: `backend/core/audit/scheduler.py` (uses Phase 01 helpers; durable enqueue via `enqueue_or_persist_failure`).

Legacy null `scan_type`: logged as `enqueue_fallback` / `legacy_null_scan_type`; may use in-process path (backfill deferred in Phase 03).

## Log events (Phase 05 — Run Now + schedule lifecycle)

| Event | When |
|-------|------|
| `run_now_received` | `POST .../run-now` accepted |
| `run_now_audit_linked` | Schedule linked to session/group after create |
| `schedule_lifecycle` | Once-schedule deactivate-after-success or re-arm on `trigger_failed` |
| `schedule_result_writeback` | Terminal audit → schedule `last_status` (`completed`/`failed`/`cancelled`) |

Module: `backend/core/audit/schedule_lifecycle.py`

**Once-lifecycle (Option A):** claim does not deactivate; deactivate after successful trigger; on `trigger_failed` restore `next_run_at` and keep active.

**Run Now stamps:** `scheduled=True`, `schedule_id`, `enqueue_trigger=run_now` (stuck recovery can see them).

## Log events (Phase 06 — Celery workers)

| Event | When |
|-------|------|
| `task_started` | Orchestrator / discover entry (`execution_source=Celery`) |
| `page_started` / `page_completed` / `page_failed` | `audit.scan_page` lifecycle |
| `platform_scan_result` | Tag parse or page collection summary (no HTML/payloads) |
| `task_finished_handoff` | Ledger drained → aggregate, or orchestrator failure |

Module: `backend/core/jobs/audit_worker_trace.py`

## Log events (Phase 07 — result persistence)

| Event | When |
|-------|------|
| `aggregate_started` | `audit.aggregate_scan` entry |
| `result_persisted` | Terminal Website Audit Results `UPDATE` |
| `terminal_failure_persisted` | Crash/enqueue/aggregate fail-closed (`status=FAIL` in log; DB `FAILED`) |
| `partial_failure_summary` | Aggregate saw failed pages but continued (`continued=true`) |

Module: `backend/core/audit/aggregation/runtime_finish.py`  
Schedule writeback: `maybe_writeback_schedule_on_terminal` → Phase 05 `writeback_schedule_on_terminal`.

## Log events (Phase 08 — failure / stuck recovery)

| Event | When |
|-------|------|
| `recovery_scan` | Recovery pass starts (`candidates_count`, `execution_source`) |
| `recovery_skip` | Candidate skipped (`reason` code, `schedule_id?`) |
| `recovery_action` | Action taken (`cancel` / `aggregate_redispatch` / `terminal_fail` / `reactivate_schedule` / `discovery_redispatch`) |
| `recovery_exhausted` | Retries exhausted → terminal FAIL (`result_id`, `error`) |

Module: `backend/core/jobs/audit_stuck_recovery.py` (+ `recover_stuck_scheduled_audits_sync` in `audit_tasks.py`, watchdog wiring in `audit_watchdog.py`).

**Eligibility:** `scheduled=True` + `schedule_id`, or `enqueue_trigger` in (`scheduled`, `run_now`) + `schedule_id`.

**Once trigger_failed re-arm cap:** `AUDIT_ONCE_TRIGGER_FAILED_MAX_REARMS` (default 3) → `trigger_failed_rearm_N` then `trigger_failed_exhausted`.

## Public API

- `build_audit_trace_context(...)`
- `log_audit_trace(event, trace)`
- `stamp_enqueue_technical_details(...)` — delegates to `_stamp_enqueue_meta`
- `enqueue_or_persist_failure(...)` — **preferred** for Manual + Scheduled + Run Now
- Phase 02: `validate_manual_run`, `insert_running_presence_audit`, `build_presence_audit_technical_details`
- Phase 03: `require_schedule_scan_type`, `normalize_scan_type_for_update`, `compute_*_next_run_at`, `log_schedule_crud`
- Phase 04: `process_due_schedules_once_sync`, `_try_claim_due_schedule`, `_start_scheduled_audit`, `try_enqueue_durable_scheduled_scan` (in `scheduler.py`)
- Phase 05: `resolve_presence_run_link`, `apply_once_lifecycle_after_trigger`, `writeback_schedule_terminal_status` / `writeback_schedule_on_terminal`, `normalize_schedule_audit_status`
- Phase 06: `log_task_started`, `log_page_event`, `log_platform_scan_result`, `log_task_finished_handoff`
- Phase 07: `persist_terminal_audit_failure`, `after_terminal_persist`, `log_result_persisted`, `log_partial_failure_summary`, `maybe_writeback_schedule_on_terminal`
- Phase 08: `is_schedule_linked_for_recovery`, `recover_stuck_awaiting_aggregate_sync`, `log_recovery_*`, reason-code constants; `recover_stuck_scheduled_audits_sync` (scheduled + Run Now)

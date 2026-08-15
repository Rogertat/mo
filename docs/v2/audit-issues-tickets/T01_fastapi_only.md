# T01 — Full audit logic can already run inside FastAPI only

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Most manual runs already in-process; operators need a clear FastAPI-only recipe and defaults that do not require Celery/Beat/Redis for queueing.

## Work

- Codify defaults/docs in operator runbooks next to existing bats (`run-backend.bat`); document env:
  - `AUDIT_DEEP_DURABLE_ORCHESTRATION=0`
  - `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1`
  - `AUDIT_SCHEDULE_API_LOOP_ENABLED=1`
  - `AUDIT_SCHEDULE_BEAT_ENABLED=0`
- Ensure schedule health messaging matches (both timers off = fail loud).
- No new execution path; no Celery cutover.

## Definition of done

- A fresh env with only FastAPI + DB + browser can run `tag_scan`, `page_scan`, and `deep_scan` (durable off) to COMPLETED without workers/beat.
- Docs list exact env + processes + API `scan_type` matrix from the facts doc.

## Proof of done

- Screenshot: process list showing only backend (no worker/beat).
- Screenshot: `POST /api/analytics-presence-audit/run` response with `audit_id` for `page_scan`.
- DB row: `analytics_presence_audits` status COMPLETED/PASS/FAIL for that id; `technical_details` has **no** `celery_task_id`.
- DB: scenario rows exist for that audit in `analytics_presence_scenarios`.

## Related

- Proof capture: [T01_FASTAPI_ONLY_PAGE_SCAN_PROOF_2026-08-06.md](../T01_FASTAPI_ONLY_PAGE_SCAN_PROOF_2026-08-06.md)

## Implemented

- Operator runbook: [OPERATOR_FASTAPI_ONLY_AUDITS.md](../../OPERATOR_FASTAPI_ONLY_AUDITS.md) — env, processes, `scan_type` matrix from facts doc.
- Launcher: `run-backend-fastapi-only.bat` pins the four env vars; `run-backend.bat` points operators at it.
- `backend/env.example` documents the same FastAPI-only defaults (no secrets).
- Schedule health: both timers off → `no_schedule_timer` fail-loud ([audit_schedule_health.py](../../../backend/core/jobs/audit_schedule_health.py)).
- No new execution path; durable stays gated / default off.
- Page-scan proof already captured for audit **967** (no `celery_task_id`; scenarios present). Human PoD still: process-list screenshot + fresh `/run` if re-proving on a clean machine.

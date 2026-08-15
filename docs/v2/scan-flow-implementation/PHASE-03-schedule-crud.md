# Phase 03 — Schedule CRUD

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-03-schedule-crud` |
| **Status** | Completed |
| **Depends on** | Phase 01 |
| **Flow segment** | UI → Backend → DB (schedule configuration only) |
| **Owns** | Create / Read / Update / Delete(soft) for `audit_schedules` |

---

## Goal

Make schedule CRUD correct, logged, and safe: every create/update/deactivate is traceable; `scan_type` is required (or safely defaulted); historical Website Audit Results are never deleted by schedule deactivate.

## In scope

- `POST /api/audit-schedules`
- `GET /api/audit-schedules`, `GET /api/projects/{id}/audit-schedules`
- `PUT /api/audit-schedules/{schedule_id}` (including `is_active=false`)
- Explicit soft-delete contract (and optional dedicated DELETE that soft-deletes, if product wants parity)
- Validation: platform, URLs, schedule_type, interval/run_at, **scan_type**
- Frontend schedule pages only if needed for validation/error surfacing
- CRUD structured logs

## Out of scope

- Beat firing (Phase 04)
- Run Now (Phase 05)
- Scan execution

## Gaps this phase closes

- Null/missing `scan_type` allowing legacy path later
- Weak CRUD logging
- Ambiguous “delete” vs soft-deactivate contract

## Investigation checklist

1. Read `create_audit_schedule`, `update_audit_schedule`, list endpoints in `base_controller.py`.
2. Read `AuditScheduleDB` model and frontend `frontend/app/schedule/page.tsx`, `frontend/app/audit/controller/page.tsx`.
3. Confirm deactivate cancels linked RUNNING audit without deleting past results.
4. Inventory existing schedules with null `scan_type` (migration/backfill need?).

## Implementation tasks

1. Require `scan_type` in `tag_scan|page_scan|deep_scan` on create; on update reject clearing it.
2. Add/confirm migration or backfill strategy for existing null `scan_type` (document if data migration deferred).
3. Document and implement soft-delete as the delete contract (or add `DELETE` alias that sets `is_active=false`).
4. Structured logs for create/read/update/delete with `operation`, `schedule_id`, `project_id`, `database_operation`.
5. Ensure update recalculates `next_run_at` correctly when timing fields change.
6. Assert deactivate does not `DELETE FROM analytics_presence_audits`.

## Required logs

| Operation | Event | Fields |
|-----------|-------|--------|
| Create | schedule_create | operation=create, schedule_id, project_id, platform, scan_type, status, database_operation=INSERT, execution_source=UI |
| Read | schedule_read (list/detail; avoid noisy per-row if paginated — log request-level) | operation=read, project_id?, status=ok |
| Update | schedule_update | operation=update, schedule_id, changed fields summary, next_run_at, database_operation=UPDATE |
| Delete/Deactivate | schedule_deactivate | operation=delete, schedule_id, status=inactive, database_operation=UPDATE |

## Tests

- Create with each platform + each scan_type
- Reject create without scan_type
- Update timing → `next_run_at` changes
- Deactivate → `is_active=false`; historical audits remain
- List pagination still correct (`test_audit_schedules_list_perf` if relevant)

## Sonar / Quality Gate

- Keep controllers thin; validation helpers preferred
- High coverage on new validation branches
- No SQL injection / unsafe raw SQL additions

## Done criteria

- [x] CRUD fully logged
- [x] `scan_type` enforced for new/updated schedules
- [x] Soft-delete contract explicit; history preserved
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

- Added `backend/core/audit/schedule_crud.py` (validation, next_run_at, serialize, structured logs via Phase 01 helpers)
- Create requires `scan_type`; update rejects clearing; `DELETE /api/audit-schedules/{id}` soft-deletes (`is_active=false`)
- Null legacy `scan_type` backfill deferred (documented in module docstring)
- Soft-deactivate cancels linked RUNNING audit but never deletes `analytics_presence_audits`
- Tests: `test_schedule_crud.py` + `test_audit_schedules_list_perf.py` — 19 passed

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-03-schedule-crud.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-03-schedule-crud.md
docs/v2/scan-flow-implementation/README.md
docs/v2/MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md

Mission:
1) Investigate schedule Create/Read/Update/Delete(soft) APIs and UI.
2) Enforce scan_type; add structured CRUD logs; clarify soft-delete without removing Website Audit Results history.
3) Fix update side-effects for next_run_at where needed.
4) Add/adjust tests for validation and deactivate-preserves-history.
5) Zero new Sonar issues; do not degrade Quality Gate metrics.

Constraints:
- Do not implement Beat trigger or Run Now here.
- Prefer soft-delete over destructive hard delete unless product explicitly requires hard delete of schedule rows only (never audit results).

Deliverable summary: files, behavior, tests, logs, follow-ups.
```

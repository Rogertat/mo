# T10 — Multiple files writing into `analytics_presence_scenarios`

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Writers in orchestrator live/final, `runtime_finish`, presence, dead category_validator, heal patch, page_collections staging.

## Work

- Canonical finish: `persist_finish_scenario_rows`.
- Keep **one** live per-URL helper for mid-run UI (shared; used by orchestrator + durable `scan_page_task` from T15) that uses `prepare_scenario_db_kwargs`.
- Stop hand-rolled final `_save_audit_data` scenario inserts where finish spine already runs; Deep in-process must not double-replace incorrectly.
- Retire presence/`category_validator` scenario saves via T16.
- PageScan: call `record_slice_interactions` instead of `_record_interactions_from_inventory`.

## Definition of done

- Grep shows scenario INSERT/replace for presence table only via shared helpers (live + finish).
- Heal may still patch status fields, not rebuild full catalogs.
- New Page/Deep/Tag paths that persist scenarios go through those helpers.

## Proof of done

- Code search screenshot / CI grep gate for `AnalyticsPresenceScenarioDB(` limited to allowed modules.
- DB: finish replace leaves one coherent scenario set; live mid-run then finish remains consistent (row counts stable after finish).

## Implementation notes (2026-08-07)

- Added `persist_live_scenario_rows` beside `persist_finish_scenario_rows` in `runtime_finish.py` (shared `_scenario_db_row` + `prepare_scenario_db_kwargs`).
- Orchestrator live persist and final `_save_audit_data` call those helpers; Deep in-process passes `persist_final_scenarios=False` so finish spine owns replace-all.
- PageScan records ledger rows via `record_slice_interactions`.
- CI gate: `backend/tests/test_scenario_writers_t10.py`.

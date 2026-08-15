# T09 — Errors in logic setting `interaction_filter_key` on `analytics_presence_scenarios`

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc + TAG_DIAGNOSTICS plan):** Early `hover_dropdown` misclass suppresses CTA; launch inline overrides; read-time soft-fill in [base_controller.py](../../../backend/controllers/base_controller.py) (~5880); `presence.py` saves without key.

## Work

- Fix classifier order: do not flip click→`hover_dropdown` before CTA probing; remove/bypass inline overrides in [engines/launch.py](../../../backend/core/audit/engines/launch.py); use [interaction_taxonomy.py](../../../backend/core/audit/interaction_taxonomy.py) + [interaction_filter_mappings.py](../../../backend/core/audit/interaction_filter_mappings.py) only.
- Ensure all live writers set key at write time (orchestrator live persist / finish kwargs).
- Remove read-time soft-fill after writers guarantee keys (or in same PR once DB rows non-null on new audits).
- Do not use `presence.run_audit` for new runs (retire in T16).

## Definition of done

- New audits: every `analytics_presence_scenarios.interaction_filter_key` non-null for rows that have a filterable interaction.
- Click/CTA rows no longer wrongly stored as `hover_dropdown` on the known misclass fixtures from TAG diagnostics.
- API `GET .../scenarios` equals DB without controller mutation.

## Proof of done

- SQL screenshot: `SELECT id, scenario_name, interaction_filter_key FROM analytics_presence_scenarios WHERE audit_id=...` — keys populated.
- Before/after on misclass fixture: CTA key present; probing not skipped.
- Diff showing soft-fill block removed from controller; API response matches raw DB.

## Implemented

- `prepare_scenario_db_kwargs` applies taxonomy at write time; orchestrator live + final save use it.
- Soft-fill removed from `get_analytics_presence_audit_scenarios`.
- Launch CTA scope uses shared classifier only (no exception-path hover/text_link overrides).
- Tests: `test_t09_filter_key_write_time.py`, classifier precedence suite, `test_prescriptive_audit_fields.py`.

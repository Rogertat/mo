# Step 3 — Full-suite pytest failures (tracked node ids)

> Captured: 2026-07-13  
> Command: `pytest tests/ -q` (coverage addopts overridden; `pytest-cov` not installed)  
> Result: **2821 passed**, 10 skipped, **32 failed**  
> Do not commit `.pytest_cache`.

## Categories

| Category | Count | Node ids |
|----------|------:|----------|
| DB mock vs live / shim patch targets | 15 | `test_database.py::*` below |
| Deploy / RUN_RUNNING + surface gate | 5 | deploy_* below |
| Interaction classify rule mismatch | 3 | interaction_discovery below |
| Contract gap codes | 5 | tracking_contract_* below |
| Heal metric match | 1 | adobe_heal_metrics below |
| Prescriptive gap code rename | 3 | prescriptive_probe below |

## Node ids

### DB connection-string mock vs live credentials / shim

- `tests/test_database.py::TestConnectionString::test_create_connection_string_mysql`
- `tests/test_database.py::TestDatabaseSessionManager::test_enter_and_exit_without_exception`
- `tests/test_database.py::TestDatabaseSessionManager::test_enter_and_exit_with_exception`
- `tests/test_database.py::TestDatabaseSessionManager::test_enter_with_retry_on_connection_error`
- `tests/test_database.py::TestDatabaseSessionManager::test_enter_with_all_retries_failed`
- `tests/test_database.py::TestDatabaseFunctions::test_get_db_success`
- `tests/test_database.py::TestDatabaseFunctions::test_get_db_idle_rollback_operational_error`
- `tests/test_database.py::TestDatabaseFunctions::test_get_db_with_exception`
- `tests/test_database.py::TestDatabaseSetup::test_create_db_and_tables_with_error`
- `tests/test_database.py::TestDatabaseSetup::test_test_connection_failure`
- `tests/test_database.py::TestPoolMonitoring::test_monitor_pool_overflow_healthy`
- `tests/test_database.py::TestPoolMonitoring::test_monitor_pool_overflow_critical`
- `tests/test_database.py::TestPoolMonitoring::test_get_connection_pool_status`
- `tests/test_database.py::TestPoolMonitoring::test_get_connection_pool_status_error`
- `tests/test_database.py::TestHealthCheck::test_health_check_unhealthy`

**Root cause:** tests patch `database.*` but implementation lives in `db.engine` (`database.py` is a re-export shim; underscore symbols are not re-exported).

### Deploy / reconciliation / surface gate

- `tests/test_deploy_request_gate_upgrades.py::test_reconciliation_fails_out_dead_runs_and_spares_healthy_rows`
- `tests/test_deploy_surface_gate.py::test_gtm_approved_request_runs_and_records_completed`
- `tests/test_deploy_surface_gate.py::test_gtm_swallowed_executor_failure_records_failed_not_completed`
- `tests/test_deploy_surface_gate.py::test_gtm_placeholder_config_repoints_to_newest_connected`
- `tests/test_deploy_surface_gate.py::test_gtm_direct_admin_run_without_request_stays_untracked`

**Notes:** `list_interrupted_running_requests` imports `RUN_RUNNING` from wrong module (`deploy_request` vs `deploy_authz`). Surface-gate failures show run status stuck at `implementing` / recorded `failed` instead of `completed`.

### Interaction classify rule mismatches

- `tests/test_interaction_discovery.py::test_classify_nav_dropdown_toggle_from_interaction_kind`
- `tests/test_interaction_discovery.py::test_classify_search_toggle_from_interaction_kind`
- `tests/test_interaction_discovery.py::test_candidates_to_discoveries_generates_contract_for_phone`

### Contract gap codes

- `tests/test_tracking_contract_comparator.py::test_compare_wrong_dl_event_fails`
- `tests/test_tracking_contract_comparator.py::test_compare_exit_link_only_with_gtm_noise_is_wrong_event`
- `tests/test_tracking_contract_comparator.py::test_compare_missing_required_field_fails`
- `tests/test_tracking_contract_comparator_platforms.py::test_compare_gtm_wrong_event`
- `tests/test_tracking_contract_comparator_platforms.py::test_compare_gtm_pass_with_internalcampaignclick_collect`

### Heal metric match

- `tests/test_adobe_heal_metrics.py::test_heal_row_does_not_match_page404_with_cta_pageload_metric`

### Prescriptive / gap rename (`missing_tracking` → `missing_datalayer`)

- `tests/test_prescriptive_probe.py::test_enrich_cta_scenario_hero_banner_missing_tracking`
- `tests/test_prescriptive_probe.py::test_enrich_gtm_cta_scenario_missing_tracking`
- `tests/test_prescriptive_probe.py::test_enrich_scroll_scenario_gtm_missing_tracking`

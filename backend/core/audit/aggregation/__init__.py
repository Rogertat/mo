"""Aggregation helpers for Deep/Page verification (Phase 6)."""

from core.audit.aggregation.exact_validation_adapter import (
    adapt_runtime_evidence_to_validation_input,
    cdp_evidence_to_engine_shape,
    run_exact_validation_from_runtime,
)
from core.audit.aggregation.runtime_finish import (
    build_audit_data_from_row,
    finish_runtime_verification,
    map_engine_validation_to_contract,
    merge_page_collection_into_audit_data,
    persist_best_effort_terminal_result,
    persist_finish_scenario_rows,
    persist_live_scenario_rows,
    persist_one_url_live,
    persist_terminal_audit_failure,
    run_finish_runtime_verification,
)
from core.audit.aggregation.audit_aggregator import (
    aggregate_runtime_audit_result,
    build_audit_coverage_summary,
    mandatory_work_is_non_terminal,
)

__all__ = [
    "adapt_runtime_evidence_to_validation_input",
    "aggregate_runtime_audit_result",
    "build_audit_coverage_summary",
    "build_audit_data_from_row",
    "cdp_evidence_to_engine_shape",
    "finish_runtime_verification",
    "mandatory_work_is_non_terminal",
    "map_engine_validation_to_contract",
    "merge_page_collection_into_audit_data",
    "persist_best_effort_terminal_result",
    "persist_finish_scenario_rows",
    "persist_live_scenario_rows",
    "persist_one_url_live",
    "persist_terminal_audit_failure",
    "run_exact_validation_from_runtime",
    "run_finish_runtime_verification",
]

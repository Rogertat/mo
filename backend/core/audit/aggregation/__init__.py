"""Aggregation helpers for Deep/Page verification (Phase 6)."""

from core.audit.aggregation.audit_aggregator import (
    aggregate_runtime_audit_result,
    build_audit_coverage_summary,
)
from core.audit.aggregation.exact_validation_adapter import (
    adapt_runtime_evidence_to_validation_input,
    run_exact_validation_from_runtime,
)
from core.audit.aggregation.runtime_finish import (
    build_audit_data_from_row,
    finish_runtime_verification,
    map_engine_validation_to_contract,
    merge_page_collection_into_audit_data,
    run_finish_runtime_verification,
)

__all__ = [
    "adapt_runtime_evidence_to_validation_input",
    "aggregate_runtime_audit_result",
    "build_audit_coverage_summary",
    "build_audit_data_from_row",
    "finish_runtime_verification",
    "map_engine_validation_to_contract",
    "merge_page_collection_into_audit_data",
    "run_exact_validation_from_runtime",
    "run_finish_runtime_verification",
]

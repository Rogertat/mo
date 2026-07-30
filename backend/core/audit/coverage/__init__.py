"""Coverage / completeness helpers for runtime scans (additive Phase 1)."""

from core.audit.coverage.completeness import (
    COMPLETE,
    FAILED,
    PARTIAL,
    build_runtime_coverage_summary,
    count_url_dispositions,
    determine_runtime_completeness_status,
)
from core.audit.coverage.completeness_gate import (
    evaluate_deep_scan_gate,
    evaluate_page_scan_gate,
)
from core.audit.coverage.ledger import CoverageLedger
from core.audit.coverage.stamp import (
    coverage_counts_from_audit,
    stamp_runtime_scan_metadata,
)

__all__ = [
    "COMPLETE",
    "PARTIAL",
    "FAILED",
    "CoverageLedger",
    "determine_runtime_completeness_status",
    "build_runtime_coverage_summary",
    "count_url_dispositions",
    "evaluate_deep_scan_gate",
    "evaluate_page_scan_gate",
    "coverage_counts_from_audit",
    "stamp_runtime_scan_metadata",
]

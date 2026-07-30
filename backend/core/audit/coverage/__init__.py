"""Audit coverage helpers: Tag Scan ledger/gate and runtime Page/Deep completeness."""

from core.audit.coverage.completeness import (
    COMPLETE,
    FAILED,
    PARTIAL,
    build_runtime_coverage_summary,
    count_url_dispositions,
    determine_runtime_completeness_status,
)
from core.audit.coverage.completeness_gate import (
    COMPLETENESS_AWAITING_BLUEPRINT,
    CompletenessGate,
    determine_tag_scan_completeness_status,
)
from core.audit.coverage.stamp import (
    coverage_counts_from_audit,
    stamp_runtime_scan_metadata,
)
from core.audit.coverage.tag_scan_ledger import TagScanCoverageLedger

__all__ = [
    # Tag Scan (TS-1 / TS-2)
    "COMPLETENESS_AWAITING_BLUEPRINT",
    "CompletenessGate",
    "TagScanCoverageLedger",
    "determine_tag_scan_completeness_status",
    # Runtime Page / Deep Scan
    "COMPLETE",
    "PARTIAL",
    "FAILED",
    "determine_runtime_completeness_status",
    "build_runtime_coverage_summary",
    "count_url_dispositions",
    "coverage_counts_from_audit",
    "stamp_runtime_scan_metadata",
]

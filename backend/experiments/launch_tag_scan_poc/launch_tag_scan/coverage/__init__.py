"""Tag Scan coverage package (Phase 9 / CDP verification analog)."""

from .completeness_gate import evaluate_tag_scan_completeness
from .ledger import TagScanLedger, build_ledger_from_parse, summarize_coverage
from .schemas import CompletenessResult, CoverageSummary, LedgerItem

__all__ = [
    "CompletenessResult",
    "CoverageSummary",
    "LedgerItem",
    "TagScanLedger",
    "build_ledger_from_parse",
    "evaluate_tag_scan_completeness",
    "summarize_coverage",
]

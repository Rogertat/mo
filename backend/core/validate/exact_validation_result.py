"""In-memory ExactValidation result (TS-3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ExactValidationResult:
    """Structured validation output; replaces reliance on shared output/*.json files."""

    total_pages: int
    scanned_pages: int
    failed_pages: int
    passed_pages: int
    issues_count: int
    negative_log: List[Dict[str, Any]] = field(default_factory=list)
    summary_rows: List[Dict[str, Any]] = field(default_factory=list)
    grouped_errors: Dict[str, List[Dict[str, str]]] = field(default_factory=dict)
    audit_session_id: Optional[str] = None
    output_paths: Optional[Dict[str, str]] = None

    def to_legacy_dict(self) -> Dict[str, Any]:
        """Dict shape historically returned by validate_data."""
        return {
            "total_pages": self.total_pages,
            "scanned_pages": self.scanned_pages,
            "failed_pages": self.failed_pages,
            "passed_pages": self.passed_pages,
            "issues_count": self.issues_count,
        }

    @property
    def exact_validation_pass(self) -> bool:
        return self.issues_count == 0 and self.failed_pages == 0

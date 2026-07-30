"""Tag Scan verification contract types (TS-0).

Frozen terminology and JSON shapes for coverage ledger, completeness gate,
and validation status. See docs/v2/cdp-scan-contract.md.

These types do not change runtime behaviour until TS-1+ wiring.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

# --- Status literals ---------------------------------------------------------

TagScanCompletenessStatus = Literal[
    "complete",
    "partial",
    "failed",
    "pending",
    "awaiting_blueprint",
]

TagScanValidationStatus = Literal[
    "no_issues",
    "issues_found",
    "not_run",
    "failed",
    "pending",
]

# Legacy values accepted on read paths during migration.
LEGACY_TAG_SCAN_VALIDATION_STATUSES = frozenset({"valid", "invalid", "pending"})

# --- Ledger ------------------------------------------------------------------

TagScanLedgerItemType = Literal[
    "container_artifact",
    "referenced_chunk",
    "parse_item",
    "xdr_expectation",
]

TagScanLedgerDisposition = Literal[
    "observed",
    "mapped",
    "missing",
    "ambiguous",
    "unsupported",
    "not_applicable",
    "failed",
    "skipped",
]

TagScanArtifactFetchStatus = Literal[
    "fetched",
    "auth_required",
    "inaccessible",
    "missing",
    "skipped",
]

TagScanParseStatus = Literal["complete", "partial", "failed"]

# XDR mapper classifications (existing xdr_mapper.py values).
TagScanXdrClassification = Literal[
    "mapped",
    "missing",
    "ambiguous",
    "unsupported",
    "not_applicable",
    "observed",
]

TERMINAL_LEDGER_DISPOSITIONS: frozenset[str] = frozenset(
    {
        "observed",
        "mapped",
        "missing",
        "ambiguous",
        "unsupported",
        "not_applicable",
        "failed",
        "skipped",
    }
)

REASON_REQUIRED_DISPOSITIONS: frozenset[str] = frozenset({"failed", "skipped"})


class TagScanSkippedItem(BaseModel):
    """One row in coverage_summary.skipped_items."""

    type: TagScanLedgerItemType
    url: str = ""
    reason: str = Field(..., description="Machine-readable reason code")
    message: str = Field(default="", description="Optional human detail")


class TagScanLedgerItem(BaseModel):
    """One durable ledger row for Tag Scan evidence collection."""

    item_id: str = Field(..., description="Stable id, e.g. artifact:<url> or xdr:<item_id>")
    item_type: TagScanLedgerItemType
    platform: str = ""
    source_url: str = ""
    artifact_url: str = ""
    disposition: TagScanLedgerDisposition
    reason_code: str = ""
    reason_message: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def requires_reason(self) -> bool:
        return self.disposition in REASON_REQUIRED_DISPOSITIONS


class TagScanLedgerSnapshot(BaseModel):
    """Persisted at technical_details.tag_scan.ledger (TS-1+)."""

    schema_version: str = "tag-scan-ledger-1"
    items: List[TagScanLedgerItem] = Field(default_factory=list)

    @property
    def row_count(self) -> int:
        return len(self.items)


class TagScanCoverageSummary(BaseModel):
    """Additive coverage_summary shape for Tag Scan (docs/v2/cdp-scan-contract.md §6)."""

    scan_type: Literal["tag_scan"] = "tag_scan"
    container_files_checked: int = 0
    container_files_fetched: int = 0
    container_files_failed: int = 0
    platforms_detected: List[str] = Field(default_factory=list)
    platforms_detected_display: List[str] = Field(default_factory=list)
    launch_rules_found: Optional[int] = None
    gtm_tags_found: Optional[int] = None
    aep_config_signals_found: Optional[int] = None
    parse_status: TagScanParseStatus = "failed"
    xdr_items_total: int = 0
    xdr_items_mapped: int = 0
    xdr_items_missing: int = 0
    xdr_items_ambiguous: int = 0
    xdr_items_unsupported: int = 0
    xdr_items_observed: int = 0
    exact_validation_run: bool = False
    exact_validation_pass: Optional[bool] = None
    ledger_row_count: int = 0
    skipped_items: List[TagScanSkippedItem] = Field(default_factory=list)

    # Optional extensions set by service today.
    draft_blueprint_available: Optional[bool] = None
    draft_metric_count: Optional[int] = None

    def model_post_init(self, __context: Any) -> None:
        if not self.exact_validation_run:
            object.__setattr__(self, "exact_validation_pass", None)


class TagScanGateResult(BaseModel):
    """Output of CompletenessGate.evaluate_tag_scan (TS-2+)."""

    status: TagScanCompletenessStatus
    reason_codes: List[str] = Field(default_factory=list)
    user_message: str = ""
    technical_details: Dict[str, Any] = Field(default_factory=dict)


class TagScanValidationResult(BaseModel):
    """Output of run_tag_scan_exact_validation (TS-4+)."""

    validation_status: TagScanValidationStatus
    exact_validation_run: bool = False
    exact_validation_pass: Optional[bool] = None
    issues: List[Dict[str, Any]] = Field(default_factory=list)

    def model_post_init(self, __context: Any) -> None:
        if not self.exact_validation_run:
            object.__setattr__(self, "exact_validation_pass", None)


def normalize_legacy_validation_status(value: str | None) -> TagScanValidationStatus:
    """Map legacy persisted values to contract validation_status."""
    normalized = str(value or "").strip().lower()
    if normalized == "valid":
        return "no_issues"
    if normalized == "invalid":
        return "issues_found"
    if normalized in {
        "no_issues",
        "issues_found",
        "not_run",
        "failed",
        "pending",
    }:
        return normalized  # type: ignore[return-value]
    return "pending"


def check_tag_scan_ledger_invariants(ledger: TagScanLedgerSnapshot) -> List[str]:
    """Return human-readable invariant violations (empty list = OK)."""
    violations: List[str] = []

    artifacts = [i for i in ledger.items if i.item_type == "container_artifact"]
    fetched = sum(1 for i in artifacts if i.disposition == "observed")
    failed = sum(1 for i in artifacts if i.disposition == "failed")
    skipped = sum(1 for i in artifacts if i.disposition == "skipped")
    accounted = fetched + failed + skipped
    if artifacts and accounted != len(artifacts):
        violations.append(
            "artifacts_discovered != artifacts_fetched + artifacts_failed + artifacts_skipped"
        )

    xdr_rows = [i for i in ledger.items if i.item_type == "xdr_expectation"]
    xdr_terminal = {
        "mapped",
        "missing",
        "ambiguous",
        "unsupported",
        "not_applicable",
        "observed",
    }
    unclassified = [i for i in xdr_rows if i.disposition not in xdr_terminal]
    if unclassified:
        violations.append(
            f"{len(unclassified)} xdr_expectation row(s) lack terminal disposition"
        )

    for item in ledger.items:
        if item.requires_reason() and not str(item.reason_code or "").strip():
            violations.append(f"ledger item {item.item_id!r} missing reason_code")

    return violations

"""TS-0 contract tests for Tag Scan verification types."""

from core.audit.tag_scan.schemas import TagScanResultPayload
from core.audit.tag_scan.verification_contract import (
    TagScanCoverageSummary,
    TagScanLedgerItem,
    TagScanLedgerSnapshot,
    check_tag_scan_ledger_invariants,
    normalize_legacy_validation_status,
)

def test_coverage_summary_defaults_match_contract():
    summary = TagScanCoverageSummary()
    assert summary.scan_type == "tag_scan"
    assert summary.exact_validation_run is False
    assert summary.exact_validation_pass is None
    assert summary.ledger_row_count == 0


def test_coverage_summary_clears_pass_when_validation_not_run():
    summary = TagScanCoverageSummary(
        exact_validation_run=False,
        exact_validation_pass=True,
    )
    assert summary.exact_validation_pass is None


def test_normalize_legacy_validation_status():
    assert normalize_legacy_validation_status("valid") == "no_issues"
    assert normalize_legacy_validation_status("invalid") == "issues_found"
    assert normalize_legacy_validation_status("issues_found") == "issues_found"
    assert normalize_legacy_validation_status("") == "pending"


def test_ledger_invariants_pass_for_balanced_snapshot():
    ledger = TagScanLedgerSnapshot(
        items=[
            TagScanLedgerItem(
                item_id="artifact:primary",
                item_type="container_artifact",
                disposition="observed",
            ),
            TagScanLedgerItem(
                item_id="chunk:secondary",
                item_type="referenced_chunk",
                disposition="failed",
                reason_code="auth_required",
            ),
            TagScanLedgerItem(
                item_id="xdr:page_load",
                item_type="xdr_expectation",
                disposition="mapped",
            ),
        ]
    )
    assert check_tag_scan_ledger_invariants(ledger) == []


def test_ledger_invariants_flag_missing_reason():
    ledger = TagScanLedgerSnapshot(
        items=[
            TagScanLedgerItem(
                item_id="chunk:secondary",
                item_type="referenced_chunk",
                disposition="skipped",
            )
        ]
    )
    violations = check_tag_scan_ledger_invariants(ledger)
    assert any("reason_code" in v for v in violations)


def test_tag_scan_result_payload_accepts_contract_status_literals():
    payload = TagScanResultPayload(
        discovery={
            "source_page_url": "https://example.com",
            "discovery_method": "static_html",
        },
        fetch={"artifacts": []},
        completeness_status="awaiting_blueprint",
        validation_status="not_run",
    )
    assert payload.completeness_status == "awaiting_blueprint"
    assert payload.validation_status == "not_run"

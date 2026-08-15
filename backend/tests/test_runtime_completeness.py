"""Unit tests for additive runtime completeness helpers."""

from unittest.mock import MagicMock, patch

from core.audit.coverage.completeness import (
    COMPLETE,
    FAILED,
    PARTIAL,
    build_runtime_coverage_summary,
    count_url_dispositions,
    determine_runtime_completeness_status,
)
from core.audit.coverage.stamp import (
    coverage_counts_from_audit,
    stamp_runtime_scan_metadata,
)


def test_complete_when_all_urls_succeed():
    assert (
        determine_runtime_completeness_status(
            total_urls=5,
            completed_urls=5,
            failed_urls=0,
        )
        == COMPLETE
    )


def test_partial_when_some_urls_fail():
    assert (
        determine_runtime_completeness_status(
            total_urls=5,
            completed_urls=4,
            failed_urls=1,
        )
        == PARTIAL
    )


def test_failed_when_more_than_half_fail():
    assert (
        determine_runtime_completeness_status(
            total_urls=5,
            completed_urls=2,
            failed_urls=3,
        )
        == FAILED
    )


def test_failed_when_cancelled():
    assert (
        determine_runtime_completeness_status(
            total_urls=5,
            completed_urls=1,
            failed_urls=0,
            cancelled=True,
        )
        == FAILED
    )


def test_build_coverage_summary_includes_status():
    summary = build_runtime_coverage_summary(
        scan_type="page_scan",
        total_urls=3,
        completed_urls=3,
        failed_urls=0,
    )
    assert summary["scan_type"] == "page_scan"
    assert summary["completeness_status"] == COMPLETE
    assert summary["urls_declared"] == 3


def test_count_url_dispositions():
    total, ok, bad = count_url_dispositions(
        successful_urls=["https://a", "https://b"],
        failed_urls=["https://c"],
    )
    assert (total, ok, bad) == (3, 2, 1)


def test_coverage_counts_from_audit_prefers_technical_lists():
    audit = MagicMock()
    audit.technical_details = {
        "requested_urls": ["https://a", "https://b", "https://c"],
        "successful_urls": ["https://a", "https://b"],
        "failed_urls": ["https://c"],
    }
    audit.evidence_summary = {}
    declared, checked, failed, skipped = coverage_counts_from_audit(audit)
    assert (declared, checked, failed, skipped) == (3, 2, 1, 0)


def test_stamp_runtime_scan_metadata_delegates_to_runtime_session_for_page_scan():
    with patch("core.audit.coverage.runtime_session.RuntimeScanSession") as mock_session_cls:
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        stamp_runtime_scan_metadata(
            audit_id=10,
            audit_session_id="sess",
            scan_type="page_scan",
        )
        mock_session.finish.assert_called_once()

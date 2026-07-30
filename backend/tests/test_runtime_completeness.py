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


def test_stamp_runtime_scan_metadata_writes_coverage_without_touching_status():
    audit = MagicMock()
    audit.overall_status = "PASS"
    audit.technical_details = {
        "requested_urls": ["https://a", "https://b"],
        "successful_urls": ["https://a", "https://b"],
        "failed_urls": [],
    }
    audit.evidence_summary = {
        "successfully_analyzed_pages": 2,
        "live_partial": True,
    }

    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm), patch(
        "sqlalchemy.orm.attributes.flag_modified"
    ):
        stamp_runtime_scan_metadata(
            audit_id=10,
            audit_session_id="sess",
            scan_type="page_scan",
        )

    assert audit.overall_status == "PASS"
    assert audit.technical_details["scan_type"] == "page_scan"
    assert audit.evidence_summary["scan_type"] == "page_scan"
    assert audit.evidence_summary["completeness_status"] == COMPLETE
    assert audit.evidence_summary["coverage_summary"]["urls_declared"] == 2
    assert "live_partial" not in audit.evidence_summary
    session.commit.assert_called_once()

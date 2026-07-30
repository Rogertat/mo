"""Integration-style tests for RuntimeScanSession gate finish path."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.audit.coverage.runtime_session import RuntimeScanSession


def test_runtime_scan_session_finish_applies_page_scan_gate():
    audit = MagicMock()
    audit.overall_status = "PASS"
    audit.technical_details = {
        "requested_urls": ["https://example.com/a", "https://example.com/b"],
        "successful_urls": ["https://example.com/a", "https://example.com/b"],
        "failed_urls": [],
    }
    audit.evidence_summary = {}

    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    runtime = RuntimeScanSession(
        audit_id=11,
        audit_session_id="sess-11",
        scan_type="page_scan",
        persist_db=False,
    )

    with patch("database.get_db_session", return_value=session_cm), patch(
        "sqlalchemy.orm.attributes.flag_modified"
    ):
        runtime.finish()

    assert audit.evidence_summary["completeness_status"] == "partial"
    assert audit.evidence_summary["coverage_summary"]["completeness_gate"]["reason_code"] == (
        "validation_not_run"
    )
    assert "coverage_ledger" in audit.technical_details

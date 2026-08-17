"""Mid-discovery / live progress counter stamps for status + loading UI."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.coverage.stamp import stamp_live_progress_counters


@pytest.mark.unit
def test_stamp_live_progress_counters_writes_ui_fields():
    audit = SimpleNamespace(
        id=912,
        audit_session_id="audit_cc5d11ce-test",
        overall_status="RUNNING",
        evidence_summary={},
        technical_details={
            "scheduled": True,
            "schedule_trigger_mode": "in_process_thread",
        },
        recommendations=["Scheduled audit in progress..."],
    )
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            ok = stamp_live_progress_counters(
                audit_id=912,
                audit_session_id="audit_cc5d11ce-test",
                total_urls=7,
                completed_urls=0,
                current_activity="Discovering URLs… 7 found",
                scan_type="deep_scan",
                discovery_in_progress=True,
                discovered_urls=[
                    "https://www.xerago.ai/",
                    "https://www.xerago.ai/about",
                ],
                discovery_source="cdp_bfs",
            )

    assert ok is True
    evidence = audit.evidence_summary
    assert evidence["total_urls"] == 7
    assert evidence["completed_urls"] == 0
    assert evidence["pages_completed"] == 0
    assert evidence["progress_percentage"] == 0
    assert evidence["live_partial"] is True
    assert evidence["discovery_in_progress"] is True
    assert evidence["requested_pages"] == 7
    assert evidence["total_pages_scanned"] == 7
    assert evidence["current_activity"] == "Discovering URLs… 7 found"
    technical = audit.technical_details
    assert technical["live_partial"] is True
    assert technical["discovery_in_progress"] is True
    assert technical["requested_urls"][0] == "https://www.xerago.ai/"
    assert audit.recommendations != ["Scheduled audit in progress..."]
    session.commit.assert_called_once()


@pytest.mark.unit
def test_stamp_live_progress_does_not_shrink_total_after_discovery():
    audit = SimpleNamespace(
        id=1,
        audit_session_id="audit_x",
        overall_status="RUNNING",
        evidence_summary={"total_urls": 10, "completed_urls": 2},
        technical_details={},
        recommendations=[],
    )
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            ok = stamp_live_progress_counters(
                audit_id=1,
                audit_session_id="audit_x",
                total_urls=4,
                completed_urls=3,
                discovery_in_progress=False,
            )

    assert ok is True
    assert audit.evidence_summary["total_urls"] == 10
    assert audit.evidence_summary["completed_urls"] == 3
    assert "discovery_in_progress" not in audit.evidence_summary


@pytest.mark.unit
def test_stamp_live_progress_skips_cancelled():
    audit = SimpleNamespace(
        id=1,
        audit_session_id="audit_x",
        overall_status="CANCELLED",
        evidence_summary={},
        technical_details={},
        recommendations=[],
    )
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        ok = stamp_live_progress_counters(
            audit_id=1,
            audit_session_id="audit_x",
            total_urls=5,
            discovery_in_progress=True,
        )

    assert ok is False
    assert audit.evidence_summary == {}

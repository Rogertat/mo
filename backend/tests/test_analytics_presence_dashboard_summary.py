from datetime import datetime
from unittest.mock import MagicMock, patch

from db.query.analytics_presence_queries import (
    aggregate_dashboard_summary_from_meta,
    clean_audit_dashboard_status,
    compute_analytics_presence_dashboard_summary,
    resolve_dashboard_row_status,
)


def test_clean_status_maps_pass_warn_fail_to_completed():
    assert clean_audit_dashboard_status("PASS") == "Completed"
    assert clean_audit_dashboard_status("WARN") == "Completed"
    assert clean_audit_dashboard_status("FAIL") == "Completed"
    assert clean_audit_dashboard_status("cancelled") == "Cancelled"
    assert clean_audit_dashboard_status("FAILED") == "Failed"
    assert clean_audit_dashboard_status("IN_PROGRESS") == "In Progress"
    assert clean_audit_dashboard_status(None) == "Yet to start"


def test_resolve_promotes_unrecognized_status_with_session():
    assert (
        resolve_dashboard_row_status("WEIRD", "session-1", has_audit=True)
        == "Completed"
    )
    assert (
        resolve_dashboard_row_status(None, "session-1", has_audit=True)
        == "Yet to start"
    )
    assert resolve_dashboard_row_status(None, None, has_audit=False) == "Yet to start"


def test_aggregate_summary_counts_and_action_needed():
    now = datetime(2026, 8, 3, 12, 0, 0)
    rows = [
        # completed this month, healthy
        (1, datetime(2026, 8, 1), "PASS", 90, "s1"),
        # completed older, action needed
        (2, datetime(2026, 1, 1), "FAIL", 40, "s2"),
        # yet to start (no audit)
        (3, datetime(2026, 8, 2), None, None, None),
        # cancelled this quarter
        (4, datetime(2026, 7, 15), "CANCELLED", 0, "s4"),
        # in progress — not in completed/yet/cancelled cards
        (5, datetime(2026, 8, 1), "RUNNING", 50, "s5"),
    ]

    summary = aggregate_dashboard_summary_from_meta(rows, row_count=5, now=now)

    assert summary["completed"] == 2
    assert summary["completed_this_month"] == 1
    assert summary["yet_to_start"] == 1
    assert summary["cancelled"] == 1
    assert summary["cancelled_this_quarter"] == 1
    assert summary["action_needed"] == 1
    assert summary["project_count"] == 5
    assert summary["row_count"] == 5


@patch("db.query.analytics_presence_queries.fetch_latest_audit_meta_for_project_statement")
def test_compute_summary_uses_single_fetch(mock_fetch):
    mock_fetch.return_value = [
        (1, datetime(2026, 8, 1), "PASS", 95, "s1"),
        (2, datetime(2026, 8, 1), None, None, None),
    ]
    db = MagicMock()
    statement = MagicMock()

    summary = compute_analytics_presence_dashboard_summary(
        db, statement, row_count=2, now=datetime(2026, 8, 3)
    )

    mock_fetch.assert_called_once_with(db, statement)
    assert summary["completed"] == 1
    assert summary["yet_to_start"] == 1
    assert summary["row_count"] == 2

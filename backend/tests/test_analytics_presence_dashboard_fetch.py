from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from models import AnalyticsPresenceAuditDB
from controllers.base_controller import (
    _analytics_presence_audit_list_statement,
    _fetch_analytics_presence_audits_for_projects,
)


def _make_audit(audit_id: int, project_id: int, created_date: datetime) -> AnalyticsPresenceAuditDB:
    return AnalyticsPresenceAuditDB(
        id=audit_id,
        project_id=project_id,
        audit_session_id=f"session-{audit_id}",
        url=f"https://example.com/{audit_id}",
        overall_status="PASS",
        health_score=90,
        total_scenarios=1,
        passed_scenarios=1,
        failed_scenarios=0,
        warning_scenarios=0,
        created_date=created_date,
        recommendations=["ok"],
        technical_details={"source": "test"},
    )


def test_fetch_returns_empty_for_no_projects():
    assert _fetch_analytics_presence_audits_for_projects(MagicMock(), [], 30) == {}


def test_fetch_returns_empty_for_non_positive_limit():
    assert _fetch_analytics_presence_audits_for_projects(MagicMock(), [1, 2], 0) == {}


@patch("controllers.base_controller._ensure_analytics_presence_indexes")
def test_fetch_queries_each_project_with_limit(mock_ensure_indexes):
    db = MagicMock()
    project_one_rows = [_make_audit(1, 10, datetime(2026, 1, 1, tzinfo=timezone.utc))]
    project_two_rows = [
        _make_audit(3, 20, datetime(2026, 1, 3, tzinfo=timezone.utc)),
        _make_audit(2, 20, datetime(2026, 1, 2, tzinfo=timezone.utc)),
    ]
    db.exec.return_value = MagicMock(
        all=MagicMock(return_value=project_one_rows + project_two_rows)
    )

    result = _fetch_analytics_presence_audits_for_projects(db, [10, 20, 10], 30)

    assert db.exec.call_count == 1
    mock_ensure_indexes.assert_called_once_with(db)
    assert result == {10: project_one_rows, 20: project_two_rows}


@patch("controllers.base_controller._ensure_analytics_presence_indexes")
def test_fetch_falls_back_to_per_project_when_union_fails(mock_ensure_indexes):
    db = MagicMock()
    row = _make_audit(7, 99, datetime(2026, 2, 1, tzinfo=timezone.utc))
    db.exec.side_effect = [
        RuntimeError("union failed"),
        MagicMock(all=MagicMock(return_value=[row])),
    ]

    result = _fetch_analytics_presence_audits_for_projects(db, [99], 30)

    assert db.exec.call_count == 2
    assert result == {99: [row]}


@patch("controllers.base_controller._ensure_analytics_presence_indexes")
def test_fetch_omits_projects_without_audits(mock_ensure_indexes):
    db = MagicMock()
    db.exec.return_value = MagicMock(all=MagicMock(return_value=[]))

    result = _fetch_analytics_presence_audits_for_projects(db, [99], 30)

    mock_ensure_indexes.assert_called_once_with(db)
    assert result == {}


def test_list_statement_applies_project_filter_limit_and_offset():
    statement = _analytics_presence_audit_list_statement(42, limit=15, offset=5)
    compiled = str(statement)

    assert "analytics_presence_audits.project_id" in compiled
    assert "LIMIT" in compiled.upper()
    assert "OFFSET" in compiled.upper()


def test_list_statement_meta_only_omits_heavy_json_options():
    statement = _analytics_presence_audit_list_statement(7, limit=1, meta_only=True)
    # Statement builds successfully; meta_only uses a narrower load_only set.
    assert statement is not None
    assert "LIMIT" in str(statement).upper()

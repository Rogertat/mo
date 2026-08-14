"""Unit coverage for mid-run Live Results URL seeding helpers."""

from unittest.mock import MagicMock, patch

from core.audit.orchestrator import AuditOrchestrator


def test_seed_urls_for_live_results_writes_requested_urls_and_live_partial():
    orch = AuditOrchestrator()
    audit = MagicMock()
    audit.overall_status = "RUNNING"
    audit.technical_details = {"requested_urls": ["https://example.com/"]}
    audit.evidence_summary = {}

    session = MagicMock()
    session.exec.return_value.first.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("core.audit.orchestrator.get_db_session", return_value=session_cm), patch(
        "sqlalchemy.orm.attributes.flag_modified"
    ):
        orch._seed_urls_for_live_results(
            audit_id=42,
            audit_session_id="sess-1",
            urls_to_process=[
                "https://example.com/",
                "https://example.com/a",
                "https://example.com/a",
                "https://example.com/b",
            ],
            audit_type="adobe_launch",
        )

    assert audit.technical_details["requested_urls"] == [
        "https://example.com/",
        "https://example.com/a",
        "https://example.com/b",
    ]
    assert audit.technical_details["live_partial"] is True
    assert audit.technical_details["multi_url_analysis"] is True
    assert audit.evidence_summary["total_urls"] == 3
    assert audit.evidence_summary["live_partial"] is True
    session.commit.assert_called_once()


def test_seed_urls_for_live_results_skips_cancelled_audit():
    orch = AuditOrchestrator()
    audit = MagicMock()
    audit.overall_status = "CANCELLED"
    audit.technical_details = {}
    audit.evidence_summary = {}

    session = MagicMock()
    session.exec.return_value.first.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("core.audit.orchestrator.get_db_session", return_value=session_cm):
        orch._seed_urls_for_live_results(
            audit_id=42,
            audit_session_id="sess-1",
            urls_to_process=["https://example.com/a", "https://example.com/b"],
            audit_type="adobe_launch",
        )

    session.commit.assert_not_called()


def test_persist_completed_url_live_keeps_interaction_filter_key():
    """Live Results scope filtering drops rows without interaction_filter_key."""
    from models.analytics_presence import AnalyticsPresenceScenarioDB

    orch = AuditOrchestrator()
    audit = MagicMock()
    audit.id = 99
    audit.overall_status = "RUNNING"
    audit.technical_details = {"requested_urls": ["https://example.com/"]}
    audit.evidence_summary = {}

    persisted_row = MagicMock()
    persisted_row.source_url = "https://example.com/"
    persisted_row.status = "FAIL"

    session = MagicMock()
    session.exec.side_effect = [
        MagicMock(first=MagicMock(return_value=audit)),
        MagicMock(all=MagicMock(return_value=[persisted_row])),
    ]
    session.query.return_value.filter.return_value.delete.return_value = None
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("core.audit.orchestrator.get_db_session", return_value=session_cm), patch(
        "sqlalchemy.orm.attributes.flag_modified"
    ), patch(
        "core.audit.scoring.calculate_weighted_health_score",
        return_value={"health_score": 40, "category_scores": {}},
    ), patch(
        "core.audit.scoring.category_scores_to_percentage_map",
        return_value={},
    ), patch(
        "core.audit.scoring.scenarios_dicts_from_db_rows",
        return_value=[{"status": "FAIL"}],
    ):
        orch._persist_completed_url_live(
            audit_id=99,
            audit_session_id="sess-live",
            source_url="https://example.com/",
            new_scenarios=[
                {
                    "scenario_id": "aep_button_click",
                    "scenario_title": "Button click",
                    "status": "FAIL",
                    "details": "missing",
                    "recommendation": "fix",
                    "evidence": [],
                    "source_url": "https://example.com/",
                    "interaction_filter_key": "button_click",
                    "category": "Interaction Tracking Audit",
                }
            ],
            total_urls=7,
            audit_type="aep_websdk",
        )

    scenario_adds = [
        call.args[0]
        for call in session.add.call_args_list
        if isinstance(call.args[0], AnalyticsPresenceScenarioDB)
    ]
    assert scenario_adds, "expected a live scenario row to be created"
    assert scenario_adds[0].interaction_filter_key == "button_click"
    assert scenario_adds[0].category == "Interaction Tracking Audit"
    assert scenario_adds[0].scenario_id == "aep_button_click"
    session.commit.assert_called()

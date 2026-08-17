"""T15: durable scan_page_task live-persists scenarios while RUNNING."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.aggregation.runtime_finish import persist_one_url_live
from models.analytics_presence import AnalyticsPresenceScenarioDB


@pytest.mark.unit
def test_persist_one_url_live_writes_scenarios_and_stamps_running():
    audit = SimpleNamespace(
        id=55,
        audit_session_id="sess-t15",
        overall_status="RUNNING",
        evidence_summary={"total_urls": 3, "completed_urls": 0},
        technical_details={"requested_urls": ["https://example.com/"]},
    )
    session = MagicMock()
    session.get.return_value = audit
    session.query.return_value.filter.return_value.delete.return_value = None
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch(
        "core.audit.aggregation.runtime_finish.get_db_session",
        return_value=session_cm,
    ), patch("core.audit.aggregation.runtime_finish.flag_modified"):
        written = persist_one_url_live(
            audit_id=55,
            audit_session_id="sess-t15",
            source_url="https://example.com/a",
            scenarios=[
                {
                    "scenario_id": "aep_button_click",
                    "scenario_title": "Button click",
                    "status": "FAIL",
                    "source_url": "https://example.com/a",
                    "interaction_filter_key": "button_click",
                    "category": "Interaction Tracking Audit",
                    "details": "missing",
                    "recommendation": "fix",
                    "evidence": [],
                }
            ],
            completed_urls=1,
            total_urls=3,
        )

    assert written == 1
    assert audit.overall_status == "RUNNING"
    assert audit.evidence_summary["live_partial"] is True
    assert audit.evidence_summary["completed_urls"] == 1
    assert audit.evidence_summary["total_urls"] == 3
    assert audit.technical_details["live_partial"] is True
    scenario_adds = [
        call.args[0]
        for call in session.add.call_args_list
        if isinstance(call.args[0], AnalyticsPresenceScenarioDB)
    ]
    assert len(scenario_adds) == 1
    assert scenario_adds[0].interaction_filter_key == "button_click"
    session.commit.assert_called()


@pytest.mark.unit
def test_persist_one_url_live_skips_cancelled():
    audit = SimpleNamespace(
        id=56,
        audit_session_id="sess-cancel",
        overall_status="CANCELLED",
        evidence_summary={},
        technical_details={},
    )
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch(
        "core.audit.aggregation.runtime_finish.get_db_session",
        return_value=session_cm,
    ):
        written = persist_one_url_live(
            audit_id=56,
            audit_session_id="sess-cancel",
            source_url="https://example.com/",
            scenarios=[{"scenario_id": "x", "status": "PASS"}],
            completed_urls=1,
            total_urls=2,
        )

    assert written == 0
    session.commit.assert_not_called()


celery = pytest.importorskip("celery")


@pytest.mark.unit
def test_scan_page_task_calls_persist_one_url_live(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-t15")
    ledger = get_page_ledger("eager-t15")
    ledger.enqueue_urls(["https://example.com/one", "https://example.com/two"])

    live_calls: list[dict] = []

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)
    monkeypatch.setattr(
        audit_tasks,
        "execute_page_collection",
        lambda url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs: {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 1,
            "failed_count": 0,
            "scenarios": [
                {
                    "scenario_id": "page_load",
                    "scenario_title": "Page View",
                    "status": "PASS",
                    "source_url": url,
                    "interaction_filter_key": "page_load",
                }
            ],
            "inventory": [],
        },
    )
    monkeypatch.setattr(audit_tasks, "_persist_page_result_to_db", lambda **kwargs: None)
    monkeypatch.setattr(
        audit_tasks, "_persist_page_collection_to_audit", lambda **kwargs: None
    )

    def _capture_live(**kwargs):
        live_calls.append(kwargs)
        return 1

    monkeypatch.setattr(audit_tasks, "persist_one_url_live", _capture_live)

    from core.jobs.audit_celery_app import audit_celery_app

    audit_celery_app.conf.task_always_eager = True
    audit_celery_app.conf.task_eager_propagates = True

    out = audit_tasks.scan_page_task.apply(
        args=["eager-t15", 101, "", "https://example.com/one"],
    ).get()
    assert out["ok"] is True
    assert out["status"] == "completed"
    assert live_calls, "expected persist_one_url_live after page collection"
    call = live_calls[0]
    assert call["audit_id"] == 101
    assert call["source_url"] == "https://example.com/one"
    assert call["completed_urls"] == 1
    assert call["total_urls"] == 2
    assert call["scenarios"][0]["scenario_id"] == "page_load"
    clear_page_ledger("eager-t15")

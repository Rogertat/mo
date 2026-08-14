"""Phase 02 — Manual / Diagnose API create + enqueue correlation tests."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**kwargs) -> AnalyticsPresenceAuditRequest:
    base = {
        "project_id": 42,
        "url": "https://example.com/",
        "audit_type": "gtm",
        "scan_type": "page_scan",
    }
    base.update(kwargs)
    return AnalyticsPresenceAuditRequest(**base)


def test_technical_details_stamp_scan_type_platforms_enqueue_trigger():
    from core.audit.manual_presence_run import build_presence_audit_technical_details
    from core.jobs.enqueue_scan import TRIGGER_MANUAL

    for platform in ("launch", "gtm", "aep_websdk"):
        for scan_type in ("tag_scan", "page_scan", "deep_scan"):
            req = _request(audit_type=platform, scan_type=scan_type)
            details = build_presence_audit_technical_details(req, platform=platform)
            assert details["scan_type"] == scan_type
            assert details["platforms"] == [platform]
            assert details["audit_type"] == platform
            assert details["enqueue_trigger"] == TRIGGER_MANUAL


def test_technical_details_multi_platform_group_fields():
    from core.audit.manual_presence_run import build_presence_audit_technical_details

    req = _request(audit_types=["launch", "gtm"], audit_type="launch")
    details = build_presence_audit_technical_details(
        req,
        platform="launch",
        audit_group_id="group-abc",
        audit_types_requested=["launch", "gtm"],
    )
    assert details["audit_group_id"] == "group-abc"
    assert details["audit_types_requested"] == ["launch", "gtm"]
    assert details["platforms"] == ["launch"]


def test_technical_details_stamp_tier_scope_snapshot():
    from core.audit.manual_presence_run import build_presence_audit_technical_details

    req = _request(
        interaction_scope=["page_load", "hover"],
        interaction_scope_mode="tier",
        interaction_scope_tier_keys=["tier_1", "not_applicable"],
        interaction_scope_by_tier={
            "tier_1": ["page_load"],
            "not_applicable": ["hover"],
        },
    )
    details = build_presence_audit_technical_details(req, platform="gtm")
    assert details["interaction_scope_mode"] == "tier"
    assert details["interaction_scope_tier_keys"] == ["tier_1", "not_applicable"]
    assert details["interaction_scope_by_tier"]["tier_1"] == ["page_load"]
    assert details["interaction_scope_by_tier"]["not_applicable"] == ["hover"]


def test_validate_manual_run_ok_and_rejected(monkeypatch):
    from core.audit import manual_presence_run as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    platforms, url = mod.validate_manual_run(_request())
    assert platforms == ["gtm"]
    assert "example.com" in url
    assert any(e == "validation_result" and t["status"] == "ok" for e, t in events)

    bad = SimpleNamespace(
        project_id=1,
        audit_types=[],
        audit_type=None,
        scan_type="page_scan",
        url="",
        urls=None,
        entry_url=None,
    )
    events.clear()
    with pytest.raises(ValueError):
        mod.validate_manual_run(bad)  # type: ignore[arg-type]
    assert any(e == "validation_result" and t["status"] == "rejected" for e, t in events)


def test_validate_manual_run_rejects_missing_url(monkeypatch):
    from core.audit import manual_presence_run as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )
    monkeypatch.setattr(mod, "resolve_page_scan_urls", lambda _req: [])

    with pytest.raises(ValueError):
        mod.validate_manual_run(_request())
    assert any(
        e == "validation_result" and t.get("status") == "rejected" for e, t in events
    )


def test_insert_running_presence_audit_logs_insert_and_stamps(monkeypatch):
    from core.audit import manual_presence_run as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    stored = {}

    class FakeAudit:
        def __init__(self, **kwargs):
            stored.update(kwargs)
            self.id = 501
            for key, value in kwargs.items():
                setattr(self, key, value)

    db = MagicMock()
    db.add = MagicMock()
    db.commit = MagicMock()
    db.refresh = MagicMock(side_effect=lambda row: setattr(row, "id", 501))

    monkeypatch.setattr(mod, "AnalyticsPresenceAuditDB", FakeAudit)

    req = _request(scan_type="tag_scan", audit_type="launch")
    row = mod.insert_running_presence_audit(
        db,
        request=req,
        platform="launch",
        audit_session_id="audit_sess_1",
        primary_url="https://example.com/",
        audit_group_id=None,
        audit_types_requested=None,
    )
    assert row.id == 501
    db.add.assert_called_once()
    db.commit.assert_called_once()
    assert stored["overall_status"] == "RUNNING"
    tech = stored["technical_details"]
    assert tech["enqueue_trigger"] == "manual"
    assert tech["platforms"] == ["launch"]
    assert tech["scan_type"] == "tag_scan"

    created = next(t for e, t in events if e == "db_audit_created")
    assert created["database_operation"] == "INSERT"
    assert created["status"] == "RUNNING"
    assert created["scan_id"] == "audit_sess_1"
    assert created["trigger"] == "manual"
    assert created["execution_source"] == "UI"


def test_insert_multi_platform_shares_group_id(monkeypatch):
    from core.audit import manual_presence_run as mod

    monkeypatch.setattr(mod, "log_audit_trace", lambda *a, **k: None)
    rows = []

    class FakeAudit:
        _next_id = 1

        def __init__(self, **kwargs):
            self.id = FakeAudit._next_id
            FakeAudit._next_id += 1
            for key, value in kwargs.items():
                setattr(self, key, value)
            rows.append(self)

    db = MagicMock()
    db.refresh = MagicMock()
    monkeypatch.setattr(mod, "AnalyticsPresenceAuditDB", FakeAudit)

    req = _request(audit_types=["gtm", "aep_websdk"], audit_type="gtm")
    group_id = "shared-group-99"
    for platform in ("gtm", "aep_websdk"):
        mod.insert_running_presence_audit(
            db,
            request=req,
            platform=platform,
            audit_session_id=f"audit_{platform}",
            primary_url="https://example.com/",
            audit_group_id=group_id,
            audit_types_requested=["gtm", "aep_websdk"],
        )

    assert len(rows) == 2
    assert {r.audit_group_id for r in rows} == {group_id}
    assert rows[0].technical_details["platforms"] == ["gtm"]
    assert rows[1].technical_details["platforms"] == ["aep_websdk"]
    assert rows[0].technical_details["enqueue_trigger"] == "manual"
    assert rows[1].technical_details["enqueue_trigger"] == "manual"


def test_schedule_presence_uses_enqueue_or_persist_failure(monkeypatch):
    """Manual schedule path must use Phase 01 contract (no silent RUNNING orphan)."""
    import asyncio

    from controllers import base_controller as ctrl

    outcomes = []

    def _fake_enqueue(*args, **kwargs):
        outcomes.append({"args": args, "kwargs": kwargs})
        return {
            "ok": False,
            "fallback_allowed": False,
            "terminal_failure_persisted": True,
            "reason": "empty_celery_task_id",
        }

    monkeypatch.setattr(ctrl, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(ctrl, "enqueue_or_persist_failure", _fake_enqueue)
    monkeypatch.setattr(
        ctrl.ScanRouter,
        "should_route",
        staticmethod(lambda _req: True),
    )
    # Avoid falling into in-process path.
    monkeypatch.setattr(
        ctrl.ScanRouter,
        "schedule_in_executor",
        staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("no fallback"))),
    )

    loop = asyncio.new_event_loop()
    monkeypatch.setattr(asyncio, "get_event_loop", lambda: loop)
    try:
        ctrl._schedule_presence_platform_audit(
            _request(scan_type="page_scan", audit_type="gtm"),
            platform="gtm",
            normalized_url="https://example.com/",
            audit_session_id="audit_manual_1",
            audit_record_id=77,
            actor_user_id=1,
            actor_email="u@example.com",
            interaction_scope=None,
            show_infrastructure_issues=False,
        )
    finally:
        loop.close()

    assert len(outcomes) == 1
    assert outcomes[0]["kwargs"].get("trigger") == "manual"
    assert outcomes[0]["kwargs"].get("allow_tag_inprocess_fallback") is True
    assert outcomes[0]["args"][1] == "audit_manual_1"
    assert outcomes[0]["args"][2] == 77


def test_api_scan_received_log_includes_project(monkeypatch):
    from core.audit import manual_presence_run as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )
    mod.log_api_scan_received(_request(project_id=99, audit_type="aep_websdk"))
    assert events[0][0] == "api_scan_received"
    assert events[0][1]["project_id"] == 99
    assert events[0][1]["operation"] == "create"
    assert "payload_summary" in events[0][1]

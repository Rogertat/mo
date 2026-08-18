"""Phase 05 — Run Now stamps, multi-platform link, once lifecycle, writeback."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from models.analytics_presence_schemas import (
    AnalyticsPresenceAuditRequest,
    AnalyticsPresenceAuditResponse,
    MultiPlatformAuditResponse,
    PlatformAuditSlot,
)


def _request(**kwargs) -> AnalyticsPresenceAuditRequest:
    base = {
        "project_id": 42,
        "url": "https://example.com/",
        "audit_type": "gtm",
        "scan_type": "page_scan",
    }
    base.update(kwargs)
    return AnalyticsPresenceAuditRequest(**base)


def test_run_now_technical_details_stamp_schedule_and_trigger():
    from core.audit.manual_presence_run import build_presence_audit_technical_details
    from core.jobs.enqueue_scan import TRIGGER_RUN_NOW

    details = build_presence_audit_technical_details(
        _request(),
        platform="gtm",
        trigger=TRIGGER_RUN_NOW,
        schedule_id=99,
    )
    assert details["enqueue_trigger"] == "run_now"
    assert details["schedule_id"] == 99
    assert details["scheduled"] is True
    assert details["platforms"] == ["gtm"]


def test_resolve_presence_run_link_multi_platform():
    from core.audit.schedule_lifecycle import resolve_presence_run_link

    multi = MultiPlatformAuditResponse(
        audit_group_id="group-1",
        platforms=[
            PlatformAuditSlot(
                audit_type="launch",
                audit_session_id="audit_a",
                audit_id=11,
                status="RUNNING",
            ),
            PlatformAuditSlot(
                audit_type="gtm",
                audit_session_id="audit_b",
                audit_id=12,
                status="RUNNING",
            ),
        ],
    )
    link = resolve_presence_run_link(multi)
    assert link["audit_session_id"] == "audit_a"
    assert link["audit_id"] == 11
    assert link["audit_group_id"] == "group-1"
    assert link["multi_platform"] is True
    assert link["platform_count"] == 2

    single = AnalyticsPresenceAuditResponse(
        audit_session_id="audit_solo",
        status="RUNNING",
        message="ok",
        audit_id=7,
    )
    solo = resolve_presence_run_link(single)
    assert solo["audit_session_id"] == "audit_solo"
    assert solo["audit_id"] == 7
    assert solo["multi_platform"] is False


def test_once_claim_keeps_active():
    """Option A: claim must not deactivate once schedules."""
    from core.audit.scheduler import _try_claim_due_schedule
    from models import utc_now

    now = utc_now()
    schedule = MagicMock()
    schedule.id = 10
    schedule.schedule_type = "once"
    schedule.next_run_at = now
    schedule.is_active = True
    schedule.project_id = 1
    schedule.audit_type = "launch"
    schedule.scan_type = "page_scan"

    result = MagicMock()
    result.rowcount = 1
    session = MagicMock()
    session.execute.return_value = result

    assert _try_claim_due_schedule(session, schedule) is True
    assert schedule.is_active is True
    assert schedule.next_run_at is None
    # CAS WHERE still checks is_active; SET values must not flip it off.
    update_stmt = session.execute.call_args[0][0]
    set_cols = {getattr(col, "key", None) or getattr(col, "name", None) for col in update_stmt._values}
    assert "is_active" not in set_cols
    assert "last_status" in set_cols
    assert "next_run_at" in set_cols


def test_once_lifecycle_deactivate_after_success_rearm_on_failure(monkeypatch):
    from core.audit import schedule_lifecycle as mod
    from models import utc_now

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    schedule = SimpleNamespace(
        id=5,
        project_id=1,
        schedule_type="once",
        is_active=True,
        next_run_at=None,
        last_audit_session_id="audit_x",
        last_status="triggering",
    )
    mod.apply_once_lifecycle_after_trigger(
        schedule, trigger_ok=True, from_status="triggering"
    )
    assert schedule.is_active is False
    assert any(e == "schedule_lifecycle" for e, _ in events)

    events.clear()
    failed = SimpleNamespace(
        id=6,
        project_id=1,
        schedule_type="once",
        is_active=True,
        next_run_at=None,
        last_audit_session_id="audit_y",
        last_status="triggering",
    )
    before = utc_now()
    mod.apply_once_lifecycle_after_trigger(
        failed, trigger_ok=False, from_status="triggering"
    )
    assert failed.is_active is True
    assert failed.next_run_at is not None
    assert failed.next_run_at >= before
    assert failed.last_status == "trigger_failed_rearm_1"
    assert any(
        e == "schedule_lifecycle"
        and t.get("once_lifecycle") == "restore_next_run_on_failure"
        for e, t in events
    )


def test_once_trigger_failed_rearm_cap_exhausts(monkeypatch):
    from core.audit import schedule_lifecycle as mod

    monkeypatch.setenv("AUDIT_ONCE_TRIGGER_FAILED_MAX_REARMS", "2")
    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    schedule = SimpleNamespace(
        id=7,
        project_id=1,
        schedule_type="once",
        is_active=True,
        next_run_at=None,
        last_audit_session_id="audit_cap",
        last_status="trigger_failed_rearm_2",
    )
    mod.apply_once_lifecycle_after_trigger(
        schedule, trigger_ok=False, from_status="trigger_failed_rearm_2"
    )
    assert schedule.is_active is False
    assert schedule.next_run_at is None
    assert schedule.last_status == "trigger_failed_exhausted"
    assert any(
        e == "schedule_lifecycle"
        and t.get("once_lifecycle") == "exhaust_trigger_failed_rearms"
        for e, t in events
    )


def test_finalize_once_trigger_failed_does_not_strand(monkeypatch):
    from core.audit import scheduler as sched
    from models import utc_now

    schedule = SimpleNamespace(
        id=8,
        project_id=2,
        schedule_type="once",
        is_active=True,
        next_run_at=None,
        last_audit_session_id=None,
        last_status="triggering",
        last_run_at=None,
        scan_type="page_scan",
        updated_date=None,
    )
    monkeypatch.setattr(sched, "log_audit_trace", lambda *a, **k: None)
    monkeypatch.setattr(sched, "utc_now", utc_now)

    status = sched._finalize_schedule_trigger(
        schedule,
        start_result={
            "ok": False,
            "audit_session_id": "audit_fail",
            "error": "enqueue_failed",
        },
    )
    assert status == "trigger_failed_rearm_1"
    assert schedule.is_active is True
    assert schedule.next_run_at is not None
    assert schedule.last_status == "trigger_failed_rearm_1"


def test_finalize_once_trigger_success_deactivates(monkeypatch):
    from core.audit import scheduler as sched
    from models import utc_now

    schedule = SimpleNamespace(
        id=9,
        project_id=2,
        schedule_type="once",
        is_active=True,
        next_run_at=None,
        last_audit_session_id=None,
        last_status="triggering",
        last_run_at=None,
        scan_type="tag_scan",
        updated_date=None,
    )
    monkeypatch.setattr(sched, "log_audit_trace", lambda *a, **k: None)
    monkeypatch.setattr(sched, "utc_now", utc_now)

    status = sched._finalize_schedule_trigger(
        schedule,
        start_result={
            "ok": True,
            "audit_session_id": "audit_ok",
            "audit_id": 1,
            "celery_task_id": "task-1",
        },
    )
    assert status == "triggered"
    assert schedule.is_active is False
    assert schedule.last_status == "triggered"


def test_writeback_schedule_terminal_completed_and_failed(monkeypatch):
    from core.audit import schedule_lifecycle as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    schedule = SimpleNamespace(
        id=20,
        project_id=3,
        last_status="manual_triggered",
        last_audit_session_id="audit_sess",
        updated_date=None,
    )
    db = MagicMock()
    db.get.return_value = schedule

    audit = SimpleNamespace(
        overall_status="PASS",
        audit_session_id="audit_sess",
        total_scenarios=2,
        failed_scenarios=0,
        technical_details={"schedule_id": 20, "scheduled": True},
        recommendations=["ok"],
    )
    ok = mod.writeback_schedule_terminal_status(
        schedule_id=20,
        audit_session_id="audit_sess",
        overall_status="PASS",
        audit=audit,
        session=db,
    )
    assert ok is True
    assert schedule.last_status == "completed"
    assert any(e == "schedule_result_writeback" for e, _ in events)

    events.clear()
    schedule.last_status = "triggered"
    crash = SimpleNamespace(
        overall_status="FAILED",
        audit_session_id="audit_sess",
        total_scenarios=0,
        failed_scenarios=0,
        technical_details={
            "schedule_id": 20,
            "scheduled": True,
            "background_failure": {"phase": "x", "reason": "boom"},
        },
        recommendations=["Audit failed: boom"],
    )
    ok_fail = mod.writeback_schedule_terminal_status(
        schedule_id=20,
        audit_session_id="audit_sess",
        overall_status="FAILED",
        audit=crash,
        session=db,
    )
    assert ok_fail is True
    assert schedule.last_status == "failed"


def test_writeback_schedule_on_terminal_alias():
    from core.audit.schedule_lifecycle import writeback_schedule_on_terminal

    with patch(
        "core.audit.schedule_lifecycle.writeback_schedule_terminal_status",
        return_value=True,
    ) as mock_wb:
        assert (
            writeback_schedule_on_terminal(
                schedule_id=1,
                audit_session_id="a",
                overall_status="PASS",
                audit_id=9,
            )
            is True
        )
        mock_wb.assert_called_once()


@pytest.mark.asyncio
async def test_run_now_path_stamps_and_links_session(monkeypatch):
    """run_audit_schedule_now uses TRIGGER_RUN_NOW and links multi-platform session."""
    from controllers import base_controller as ctrl
    from models import utc_now

    schedule = SimpleNamespace(
        id=55,
        project_id=7,
        is_active=True,
        target_url="https://example.com/",
        target_urls_json=None,
        audit_depth="single",
        audit_type="launch",
        scan_type="tag_scan",
        interaction_scope=None,
        last_status=None,
        last_run_at=None,
        last_audit_session_id=None,
        updated_date=None,
    )
    db = MagicMock()
    db.get.return_value = schedule
    user = SimpleNamespace(id=1, email="a@b.com", role="admin")

    multi = MultiPlatformAuditResponse(
        audit_group_id="g1",
        platforms=[
            PlatformAuditSlot(
                audit_type="launch",
                audit_session_id="audit_linked",
                audit_id=101,
                status="RUNNING",
            )
        ],
    )

    events = []

    async def fake_execute(request, db_sess, current_user, *, trigger, schedule_id):
        assert trigger == "run_now"
        assert schedule_id == 55
        return multi

    monkeypatch.setattr(ctrl, "_ensure_audit_schedule_schema", lambda _db: None)
    monkeypatch.setattr(ctrl, "deny_viewer_write", lambda _u: None)
    monkeypatch.setattr(ctrl, "_execute_presence_audit_run", fake_execute)
    monkeypatch.setattr(ctrl, "log_activity", lambda *a, **k: None)
    monkeypatch.setattr(
        ctrl,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )
    monkeypatch.setattr(ctrl, "utc_now", utc_now)

    result = await ctrl.run_audit_schedule_now(55, db, user)
    assert result["audit_session_id"] == "audit_linked"
    assert result["audit_group_id"] == "g1"
    assert schedule.last_audit_session_id == "audit_linked"
    assert schedule.last_status == "manual_triggered"
    assert any(e == "run_now_received" for e, _ in events)
    assert any(e == "run_now_audit_linked" for e, _ in events)


def test_insert_run_now_stamps_trigger(monkeypatch):
    from core.audit import manual_presence_run as mod
    from core.jobs.enqueue_scan import TRIGGER_RUN_NOW

    monkeypatch.setattr(mod, "log_audit_trace", lambda *a, **k: None)

    class FakeAudit:
        def __init__(self, **kwargs):
            self.id = 1
            for key, value in kwargs.items():
                setattr(self, key, value)

    db = MagicMock()
    monkeypatch.setattr(mod, "AnalyticsPresenceAuditDB", FakeAudit)

    row = mod.insert_running_presence_audit(
        db,
        request=_request(),
        platform="gtm",
        audit_session_id="audit_rn",
        primary_url="https://example.com/",
        audit_group_id=None,
        audit_types_requested=None,
        trigger=TRIGGER_RUN_NOW,
        schedule_id=44,
    )
    assert row.technical_details["enqueue_trigger"] == "run_now"
    assert row.technical_details["schedule_id"] == 44
    assert row.technical_details["scheduled"] is True

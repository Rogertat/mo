"""Unit tests for Phase 01 audit enqueue correlation contract."""

from __future__ import annotations

from unittest.mock import MagicMock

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


def test_build_audit_trace_context_maps_trigger_to_execution_source():
    from core.jobs.audit_enqueue_contract import (
        TRIGGER_MANUAL,
        TRIGGER_RUN_NOW,
        TRIGGER_SCHEDULED,
        build_audit_trace_context,
        execution_source_for_trigger,
    )

    assert execution_source_for_trigger(TRIGGER_MANUAL) == "UI"
    assert execution_source_for_trigger(TRIGGER_RUN_NOW) == "UI"
    assert execution_source_for_trigger(TRIGGER_SCHEDULED) == "scheduler"

    trace = build_audit_trace_context(
        project_id=1,
        schedule_id=9,
        audit_session_id="audit_abc",
        audit_id=100,
        trigger=TRIGGER_SCHEDULED,
        operation="create",
        status="enqueue_attempt",
        scan_type="page_scan",
        platform="gtm",
    )
    assert trace["execution_source"] == "scheduler"
    assert trace["scan_id"] == "audit_abc"
    assert trace["result_id"] == 100
    assert trace["schedule_id"] == 9
    assert "error" not in trace


def test_trigger_stamps_differ_for_manual_scheduled_run_now():
    from core.jobs.audit_enqueue_contract import (
        TRIGGER_MANUAL,
        TRIGGER_RUN_NOW,
        TRIGGER_SCHEDULED,
        build_audit_trace_context,
    )

    manual = build_audit_trace_context(trigger=TRIGGER_MANUAL, audit_session_id="a")
    scheduled = build_audit_trace_context(
        trigger=TRIGGER_SCHEDULED, schedule_id=3, audit_session_id="a"
    )
    run_now = build_audit_trace_context(
        trigger=TRIGGER_RUN_NOW, schedule_id=3, audit_session_id="a"
    )
    assert manual["trigger"] == "manual"
    assert scheduled["trigger"] == "scheduled"
    assert run_now["trigger"] == "run_now"
    assert manual["execution_source"] == "UI"
    assert scheduled["execution_source"] == "scheduler"
    assert run_now["execution_source"] == "UI"


def test_enqueue_or_persist_failure_success_logs_and_returns_task_id(monkeypatch):
    from core.jobs import audit_enqueue_contract as mod

    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    events = []

    def _capture(event, trace, level=None):
        events.append((event, dict(trace)))

    monkeypatch.setattr(mod, "log_audit_trace", _capture)
    monkeypatch.setattr(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        lambda *args, **kwargs: {
            "ok": True,
            "celery_task_id": "task-123",
            "scan_type": "page_scan",
            "trigger": "manual",
        },
    )

    outcome = mod.enqueue_or_persist_failure(
        _request(),
        "audit_ok",
        10,
        trigger=mod.TRIGGER_MANUAL,
    )
    assert outcome["ok"] is True
    assert outcome["celery_task_id"] == "task-123"
    assert outcome["fallback_allowed"] is False
    assert outcome["terminal_failure_persisted"] is False
    assert events[0][0] == "enqueue_attempt"
    assert events[1][0] == "enqueue_success"
    assert events[1][1]["task_id"] == "task-123"
    assert events[1][1]["status"] == "queued"
    assert events[1][1]["database_operation"] == "UPDATE"


def test_empty_celery_task_id_is_not_success(monkeypatch):
    from core.jobs import audit_enqueue_contract as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append(event),
    )
    monkeypatch.setattr(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        lambda *args, **kwargs: {
            "ok": True,
            "celery_task_id": None,
            "scan_type": "page_scan",
        },
    )
    persist = MagicMock(return_value=True)
    monkeypatch.setattr(mod, "_persist_enqueue_failure", persist)

    outcome = mod.enqueue_or_persist_failure(
        _request(scan_type="page_scan"),
        "audit_empty",
        11,
        schedule_id=5,
        trigger=mod.TRIGGER_SCHEDULED,
        allow_tag_inprocess_fallback=False,
    )
    assert outcome["ok"] is False
    assert outcome["celery_task_id"] is None
    assert outcome["reason"] == "empty_celery_task_id"
    assert outcome["fallback_allowed"] is False
    assert outcome["terminal_failure_persisted"] is True
    persist.assert_called_once()
    assert "enqueue_failure" in events
    assert "terminal_failure_persisted" in events or persist.called


def test_tag_scan_may_fallback_without_terminal_fail(monkeypatch):
    from core.jobs import audit_enqueue_contract as mod

    monkeypatch.setattr(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        lambda *args, **kwargs: {
            "ok": False,
            "skip_celery": True,
            "reason": "foreign_workers",
            "scan_type": "tag_scan",
        },
    )
    persist = MagicMock(return_value=True)
    monkeypatch.setattr(mod, "_persist_enqueue_failure", persist)
    monkeypatch.setattr(mod, "log_audit_trace", lambda *a, **k: None)

    outcome = mod.enqueue_or_persist_failure(
        _request(scan_type="tag_scan", audit_type="launch"),
        "audit_tag",
        12,
        trigger=mod.TRIGGER_MANUAL,
        allow_tag_inprocess_fallback=True,
    )
    assert outcome["ok"] is False
    assert outcome["fallback_allowed"] is True
    assert outcome["terminal_failure_persisted"] is False
    persist.assert_not_called()


def test_durable_off_allows_fallback(monkeypatch):
    from core.jobs import audit_enqueue_contract as mod

    monkeypatch.setattr(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(mod, "log_audit_trace", lambda *a, **k: None)

    outcome = mod.enqueue_or_persist_failure(
        _request(),
        "audit_legacy",
        13,
        trigger=mod.TRIGGER_MANUAL,
    )
    assert outcome["ok"] is False
    assert outcome["fallback_allowed"] is True
    assert outcome["reason"] == "durable_off_or_legacy"


def test_enqueue_failure_log_includes_required_keys(monkeypatch):
    from core.jobs import audit_enqueue_contract as mod

    captured = []

    def _capture(event, trace, level=None):
        captured.append((event, dict(trace)))

    monkeypatch.setattr(mod, "log_audit_trace", _capture)
    monkeypatch.setattr(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        lambda *a, **k: {
            "ok": False,
            "blocked": True,
            "reason": "enqueue_blocked",
            "scan_type": "deep_scan",
        },
    )
    monkeypatch.setattr(mod, "_persist_enqueue_failure", MagicMock(return_value=True))

    mod.enqueue_or_persist_failure(
        _request(scan_type="deep_scan", audit_type="aep_websdk"),
        "audit_deep",
        99,
        schedule_id=7,
        trigger=mod.TRIGGER_SCHEDULED,
    )
    failure = next(t for e, t in captured if e == "enqueue_failure")
    for key in (
        "project_id",
        "schedule_id",
        "scan_id",
        "audit_id",
        "platform",
        "scan_type",
        "execution_source",
        "operation",
        "status",
        "error",
        "result_id",
    ):
        assert key in failure, f"missing {key}"
    assert failure["execution_source"] == "scheduler"
    assert failure["status"] == "failed"

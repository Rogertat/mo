"""Tests for audit schedule runtime health detection."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


def test_assess_ok_when_api_loop_enabled(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "1")
    with patch(
        "core.jobs.audit_schedule_health.count_active_schedules_sync",
        return_value=5,
    ):
        from core.jobs.audit_schedule_health import assess_schedule_runtime_health

        report = assess_schedule_runtime_health()
    assert report["status"] == "ok_api_loop"
    assert report["issues"] == []


def test_assess_error_when_no_timer_and_active_schedules(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "0")
    with patch(
        "core.jobs.audit_schedule_health.count_active_schedules_sync",
        return_value=2,
    ):
        with patch(
            "core.jobs.audit_schedule_health.ping_audit_celery_workers",
            return_value={"ok": False, "workers": []},
        ):
            from core.jobs.audit_schedule_health import assess_schedule_runtime_health

            report = assess_schedule_runtime_health()
    assert "no_schedule_timer" in report["issues"]
    assert report["status"] == "error"


def test_assess_error_when_both_timers_off_even_with_zero_schedules(monkeypatch):
    """Both timers off must fail loud regardless of active schedule count."""
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "0")
    with patch(
        "core.jobs.audit_schedule_health.count_active_schedules_sync",
        return_value=0,
    ):
        from core.jobs.audit_schedule_health import assess_schedule_runtime_health

        report = assess_schedule_runtime_health()
    assert report["issues"] == ["no_schedule_timer"]
    assert report["status"] == "error"

def test_assess_error_when_beat_heartbeat_missing(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "1")
    with patch(
        "core.jobs.audit_schedule_health.count_active_schedules_sync",
        return_value=1,
    ):
        with patch(
            "core.jobs.audit_task_config.read_schedule_sweep_heartbeat_age_seconds",
            return_value=None,
        ):
            with patch(
                "core.jobs.audit_schedule_health.ping_audit_celery_workers",
                return_value={"ok": False, "workers": [], "error": "no_workers"},
            ):
                from core.jobs.audit_schedule_health import assess_schedule_runtime_health

                report = assess_schedule_runtime_health()
    assert "beat_not_running" in report["issues"]
    assert "worker_not_running" in report["issues"]


def test_assess_ok_when_heartbeat_and_workers_recent(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "1")
    with patch(
        "core.jobs.audit_schedule_health.count_active_schedules_sync",
        return_value=3,
    ):
        with patch(
            "core.jobs.audit_task_config.read_schedule_sweep_heartbeat_age_seconds",
            return_value=15.0,
        ):
            with patch(
                "core.jobs.audit_schedule_health.ping_audit_celery_workers",
                return_value={"ok": True, "workers": ["celery@host"]},
            ):
                with patch(
                    "core.jobs.audit_schedule_health.orchestrator_queue_depth",
                    return_value=0,
                ):
                    from core.jobs.audit_schedule_health import assess_schedule_runtime_health

                    report = assess_schedule_runtime_health()
    assert report["status"] == "ok_external_celery"
    assert report["issues"] == []


def test_sweep_task_records_heartbeat(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "1")
    from core.jobs import audit_tasks

    with patch(
        "core.audit.scheduler.process_due_schedules_once_sync",
        return_value={"ok": True, "triggered": 0, "failed": 0, "skipped_inactive": 0, "due": 0},
    ):
        with patch("core.jobs.audit_task_config.record_schedule_sweep_heartbeat") as mock_hb:
            result = audit_tasks.sweep_due_schedules_task.run()
    assert result["ok"] is True
    mock_hb.assert_called_once()


def test_log_schedule_runtime_health_dedupes(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", "0")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "0")
    report = {
        "status": "error",
        "issues": ["no_schedule_timer"],
        "active_schedules": 1,
        "beat_interval_seconds": 30,
        "sweep_heartbeat_age_seconds": None,
        "sweep_stale_threshold_seconds": 90,
        "orchestrator_queue_depth": 0,
        "celery_worker_ping_error": "no_workers",
    }
    from core.jobs.audit_schedule_health import log_schedule_runtime_health

    with patch(
        "core.jobs.audit_schedule_health.assess_schedule_runtime_health",
        return_value=report,
    ):
        with patch("core.jobs.audit_schedule_health.logger") as mock_logger:
            log_schedule_runtime_health()
            log_schedule_runtime_health()
    assert mock_logger.error.call_count == 2  # one issue line + hint line, once only


def test_count_active_audit_schedules():
    from db.query.audit_queries import count_active_audit_schedules

    session = MagicMock()
    session.exec.return_value.one.return_value = 4
    assert count_active_audit_schedules(session) == 4

"""Tests for scheduled-audit stuck recovery (must not cancel fresh runs)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch


def test_recover_stuck_does_not_cancel_young_running_audit(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420")

    young_audit = MagicMock()
    young_audit.audit_session_id = "audit_young"
    young_audit.overall_status = "RUNNING"
    young_audit.total_scenarios = 0
    young_audit.id = 1
    young_audit.technical_details = {"scheduled": True, "schedule_id": 12}
    young_audit.created_date = datetime.now(timezone.utc) - timedelta(seconds=30)

    schedule = MagicMock()
    schedule.id = 12
    schedule.schedule_type = "once"
    schedule.is_active = False
    schedule.last_status = "triggered"

    session = MagicMock()
    session.exec.return_value.all.return_value = [young_audit]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

            result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert result["skipped_count"] == 1


def test_recover_stuck_cancels_old_running_audit(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420")

    old_audit = MagicMock()
    old_audit.audit_session_id = "audit_old"
    old_audit.overall_status = "RUNNING"
    old_audit.total_scenarios = 0
    old_audit.id = 2
    old_audit.technical_details = {"scheduled": True, "schedule_id": 12}
    old_audit.evidence_summary = {}
    old_audit.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    schedule = MagicMock()
    schedule.id = 12
    schedule.schedule_type = "once"
    schedule.is_active = False
    schedule.last_status = "triggered"

    session = MagicMock()
    session.exec.return_value.all.return_value = [old_audit]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            with patch(
                "core.audit.aggregation.runtime_finish.after_terminal_persist"
            ):
                from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

                result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_called_once_with("audit_old", ttl_seconds=3600)
    assert result["recovered_count"] == 1
    assert result["recovered"] == ["audit_old"]


def test_recover_stuck_includes_run_now_stamps(monkeypatch):
    """Phase 08: Run Now stamps (scheduled + enqueue_trigger=run_now) are recoverable."""
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420")

    run_now = MagicMock()
    run_now.audit_session_id = "audit_run_now"
    run_now.overall_status = "RUNNING"
    run_now.total_scenarios = 0
    run_now.id = 3
    run_now.technical_details = {
        "scheduled": True,
        "schedule_id": 55,
        "enqueue_trigger": "run_now",
    }
    run_now.evidence_summary = {}
    run_now.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    schedule = MagicMock()
    schedule.id = 55
    schedule.schedule_type = "recurring"
    schedule.is_active = True
    schedule.last_status = "manual_triggered"

    session = MagicMock()
    session.exec.return_value.all.return_value = [run_now]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            with patch(
                "core.audit.aggregation.runtime_finish.after_terminal_persist"
            ):
                from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

                result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_called_once_with("audit_run_now", ttl_seconds=3600)
    assert result["recovered_count"] == 1


def test_recover_stuck_skips_when_retry_cap_hit(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "100")

    audit = MagicMock()
    audit.audit_session_id = "audit_retry_cap"
    audit.overall_status = "RUNNING"
    audit.total_scenarios = 0
    audit.id = 4
    audit.technical_details = {"scheduled": True, "schedule_id": 9}
    audit.evidence_summary = {}
    audit.created_date = datetime.now(timezone.utc) - timedelta(seconds=500)

    schedule = MagicMock()
    schedule.id = 9
    schedule.schedule_type = "once"
    schedule.is_active = True
    schedule.last_status = "retry_due_to_stuck_audit"

    session = MagicMock()
    session.exec.return_value.all.return_value = [audit]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

            result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert result["skipped_count"] == 1


def test_schedule_stuck_does_not_cancel_discovering_deep_scan(monkeypatch):
    """xerago bug: 420s schedule stuck must not cancel healthy Deep discovery."""
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420")
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "1080")

    discovering = MagicMock()
    discovering.audit_session_id = "audit_c99c5807"
    discovering.overall_status = "RUNNING"
    discovering.total_scenarios = 0
    discovering.id = 5
    discovering.technical_details = {
        "scheduled": True,
        "schedule_id": 77,
        "durable_orchestration": True,
        "scan_type": "deep_scan",
        "durable_phase": "DISCOVERING",
        "discovery_deferred_to_celery": True,
        "discovery_in_progress": True,
    }
    discovering.evidence_summary = {
        "discovery_in_progress": True,
        "current_activity": "Discovering URLs… 237 found",
    }
    # Past 420s schedule threshold, still within discovery window.
    discovering.created_date = datetime.now(timezone.utc) - timedelta(seconds=600)

    schedule = MagicMock()
    schedule.id = 77
    schedule.schedule_type = "recurring"
    schedule.is_active = True
    schedule.last_status = "triggered"

    session = MagicMock()
    session.exec.return_value.all.return_value = [discovering]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            with patch(
                "core.jobs.audit_stuck_recovery._discovery_heartbeat_fresh",
                return_value=True,
            ):
                from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

                result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert discovering.overall_status == "RUNNING"


def test_schedule_stuck_skips_deep_scan_within_discovery_budget(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420")
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "1080")

    discovering = MagicMock()
    discovering.audit_session_id = "audit_deep_budget"
    discovering.overall_status = "RUNNING"
    discovering.total_scenarios = 0
    discovering.id = 6
    discovering.technical_details = {
        "scheduled": True,
        "schedule_id": 88,
        "durable_orchestration": True,
        "scan_type": "deep_scan",
        "durable_phase": "DISCOVERING",
        "discovery_deferred_to_celery": True,
    }
    discovering.evidence_summary = {}
    discovering.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    schedule = MagicMock()
    schedule.id = 88
    schedule.schedule_type = "once"
    schedule.is_active = False
    schedule.last_status = "triggered"

    session = MagicMock()
    session.exec.return_value.all.return_value = [discovering]
    session.get.return_value = schedule

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_task_config.set_cancel_requested"
        ) as mock_cancel:
            with patch(
                "core.jobs.audit_stuck_recovery._discovery_heartbeat_fresh",
                return_value=False,
            ):
                from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

                result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert discovering.overall_status == "RUNNING"


def test_is_schedule_linked_for_recovery_run_now_without_scheduled_flag():
    from core.jobs.audit_stuck_recovery import is_schedule_linked_for_recovery

    ok, reason = is_schedule_linked_for_recovery(
        {"enqueue_trigger": "run_now", "schedule_id": 3}
    )
    assert ok is True
    assert "run_now" in reason

    bad, bad_reason = is_schedule_linked_for_recovery({"enqueue_trigger": "manual"})
    assert bad is False
    assert bad_reason

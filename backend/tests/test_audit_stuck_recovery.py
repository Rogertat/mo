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
    old_audit.technical_details = {"scheduled": True, "schedule_id": 12}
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
            from core.jobs.audit_tasks import recover_stuck_scheduled_audits_sync

            result = recover_stuck_scheduled_audits_sync()

    mock_cancel.assert_called_once_with("audit_old", ttl_seconds=3600)
    assert result["recovered_count"] == 1
    assert result["recovered"] == ["audit_old"]

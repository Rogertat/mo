"""Tests for durable stuck-audit recovery (manual durable no-worker hangs)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from core.jobs.audit_stuck_recovery import (
    durable_stuck_threshold_seconds,
    recover_stuck_durable_audits_sync,
    utc_age_seconds,
)


def test_utc_age_seconds_handles_naive_and_aware():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    naive = datetime(2026, 1, 1, 11, 0)
    assert utc_age_seconds(naive, now) == 3600.0
    aware = datetime(2026, 1, 1, 11, 30, tzinfo=timezone.utc)
    assert utc_age_seconds(aware, now) == 1800.0
    assert utc_age_seconds(None, now) is None


def test_durable_stuck_threshold_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", raising=False)
    monkeypatch.delenv("AUDIT_DISCOVERING_STUCK_SECONDS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    assert durable_stuck_threshold_seconds() == 1800


def test_recover_durable_skips_when_flag_off(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    result = recover_stuck_durable_audits_sync()
    assert result["ok"] is False
    assert result["recovered_count"] == 0


def test_recover_durable_skips_young_audit(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "1800")

    young = MagicMock()
    young.audit_session_id = "dur-young"
    young.overall_status = "RUNNING"
    young.total_scenarios = 0
    young.technical_details = {"durable_orchestration": True}
    young.created_date = datetime.now(timezone.utc) - timedelta(seconds=60)

    session = MagicMock()
    session.exec.return_value.all.return_value = [young]

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch("core.jobs.audit_task_config.set_cancel_requested") as mock_cancel:
            result = recover_stuck_durable_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert result["skipped_count"] == 1


def test_recover_durable_fails_old_manual_audit(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "1800")

    old = MagicMock()
    old.audit_session_id = "dur-old"
    old.overall_status = "RUNNING"
    old.total_scenarios = 0
    # Page-scan style durable hang (not Deep Scan discovery).
    old.technical_details = {
        "durable_orchestration": True,
        "scan_type": "page_scan",
        "celery_task_id": "task-1",
        "durable_phase": "SCANNING_PAGES",
    }
    old.evidence_summary = {}
    old.created_date = datetime.now(timezone.utc) - timedelta(seconds=2400)

    session = MagicMock()
    session.exec.return_value.all.return_value = [old]

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch("core.jobs.audit_task_config.set_cancel_requested") as mock_cancel:
            with patch(
                "core.jobs.audit_stuck_recovery._ledger_progress_counts",
                return_value={
                    "page_count": 0,
                    "queued": 0,
                    "leased": 0,
                    "completed": 0,
                    "failed": 0,
                    "deferred": 0,
                },
            ):
                with patch(
                    "core.audit.aggregation.runtime_finish.after_terminal_persist"
                ):
                    result = recover_stuck_durable_audits_sync()

    mock_cancel.assert_called_once_with("dur-old", ttl_seconds=3600)
    assert result["recovered_count"] == 1
    assert result["recovered"] == ["dur-old"]
    assert old.overall_status == "FAILED"
    assert old.technical_details["stuck_recovered"] is True
    assert "error_message" in old.technical_details
    session.commit.assert_called()


def test_recover_durable_skips_deep_scan_discovering(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "1800")
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "1080")

    discovering = MagicMock()
    discovering.audit_session_id = "dur-disc"
    discovering.overall_status = "RUNNING"
    discovering.total_scenarios = 0
    discovering.technical_details = {
        "durable_orchestration": True,
        "scan_type": "deep_scan",
        "durable_phase": "DISCOVERING",
        "discovery_deferred_to_celery": True,
        "discovery_in_progress": True,
    }
    discovering.evidence_summary = {"discovery_in_progress": True}
    discovering.created_date = datetime.now(timezone.utc) - timedelta(seconds=2400)

    session = MagicMock()
    session.exec.return_value.all.return_value = [discovering]

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch("core.jobs.audit_task_config.set_cancel_requested") as mock_cancel:
            with patch(
                "core.jobs.audit_stuck_recovery._discovery_heartbeat_fresh",
                return_value=False,
            ):
                result = recover_stuck_durable_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0
    assert discovering.overall_status == "RUNNING"


def test_recover_durable_skips_non_durable(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "100")

    plain = MagicMock()
    plain.audit_session_id = "plain"
    plain.overall_status = "RUNNING"
    plain.total_scenarios = 0
    plain.technical_details = {}
    plain.created_date = datetime.now(timezone.utc) - timedelta(seconds=500)

    session = MagicMock()
    session.exec.return_value.all.return_value = [plain]

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch("core.jobs.audit_task_config.set_cancel_requested") as mock_cancel:
            result = recover_stuck_durable_audits_sync()

    mock_cancel.assert_not_called()
    assert result["recovered_count"] == 0


def test_recover_awaiting_aggregate_redispatches(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_AGGREGATE_STUCK_SECONDS", "120")
    monkeypatch.setenv("AUDIT_AGGREGATE_REDISPATCH_MAX", "2")

    from core.jobs.audit_stuck_recovery import recover_stuck_awaiting_aggregate_sync

    stuck = MagicMock()
    stuck.audit_session_id = "agg-stuck"
    stuck.id = 99
    stuck.overall_status = "RUNNING"
    stuck.total_scenarios = 5
    stuck.technical_details = {
        "durable_orchestration": True,
        "scan_type": "page_scan",
        "durable_phase": "AGGREGATING",
        "enqueue_trigger": "run_now",
        "schedule_id": 44,
        "scheduled": True,
    }
    stuck.evidence_summary = {}
    stuck.created_date = datetime.now(timezone.utc) - timedelta(seconds=600)

    session = MagicMock()
    session.exec.return_value.all.return_value = [stuck]

    ledger = MagicMock()
    ledger.is_drain_complete.return_value = True

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.audit.deep_scan.page_ledger.get_page_ledger",
            return_value=ledger,
        ):
            with patch(
                "core.jobs.audit_watchdog.maybe_dispatch_aggregate",
                return_value={"dispatched": True},
            ) as mock_agg:
                result = recover_stuck_awaiting_aggregate_sync()

    mock_agg.assert_called_once()
    assert result["redispatched_count"] == 1
    assert result["failed_count"] == 0
    assert stuck.technical_details["aggregate_redispatch_count"] == 1


def test_recover_awaiting_aggregate_terminal_on_retry_cap(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_AGGREGATE_STUCK_SECONDS", "60")
    monkeypatch.setenv("AUDIT_AGGREGATE_REDISPATCH_MAX", "2")

    from core.jobs.audit_stuck_recovery import recover_stuck_awaiting_aggregate_sync

    stuck = MagicMock()
    stuck.audit_session_id = "agg-exhausted"
    stuck.id = 100
    stuck.overall_status = "RUNNING"
    stuck.total_scenarios = 3
    stuck.technical_details = {
        "durable_orchestration": True,
        "scan_type": "page_scan",
        "aggregate_redispatch_count": 2,
        "scheduled": True,
        "schedule_id": 1,
    }
    stuck.evidence_summary = {}
    stuck.created_date = datetime.now(timezone.utc) - timedelta(seconds=400)

    session = MagicMock()
    session.exec.return_value.all.return_value = [stuck]

    ledger = MagicMock()
    ledger.is_drain_complete.return_value = True

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.audit.deep_scan.page_ledger.get_page_ledger",
            return_value=ledger,
        ):
            with patch(
                "core.jobs.audit_task_config.set_cancel_requested"
            ):
                with patch(
                    "core.audit.aggregation.runtime_finish.persist_terminal_audit_failure",
                    return_value=True,
                ) as mock_fail:
                    result = recover_stuck_awaiting_aggregate_sync()

    mock_fail.assert_called_once()
    assert result["failed_count"] == 1
    assert result["redispatched_count"] == 0


def test_recover_awaiting_aggregate_skips_healthy_discovery(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_AGGREGATE_STUCK_SECONDS", "60")

    from core.jobs.audit_stuck_recovery import recover_stuck_awaiting_aggregate_sync

    discovering = MagicMock()
    discovering.audit_session_id = "agg-disc"
    discovering.id = 101
    discovering.overall_status = "RUNNING"
    discovering.total_scenarios = 0
    discovering.technical_details = {
        "durable_orchestration": True,
        "scan_type": "deep_scan",
        "durable_phase": "DISCOVERING",
        "discovery_deferred_to_celery": True,
    }
    discovering.evidence_summary = {"discovery_in_progress": True}
    discovering.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    session = MagicMock()
    session.exec.return_value.all.return_value = [discovering]

    with patch("sqlmodel.Session") as mock_session_cls:
        mock_session_cls.return_value.__enter__.return_value = session
        with patch(
            "core.jobs.audit_watchdog.maybe_dispatch_aggregate"
        ) as mock_agg:
            result = recover_stuck_awaiting_aggregate_sync()

    mock_agg.assert_not_called()
    assert result["redispatched_count"] == 0
    assert result["failed_count"] == 0
    assert discovering.overall_status == "RUNNING"

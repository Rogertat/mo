"""Tests for Beat-driven audit schedule sweep (no FastAPI required)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest


def test_sweep_due_schedules_task_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "0")
    from celery.exceptions import Ignore

    from core.jobs.audit_tasks import sweep_due_schedules_task

    with pytest.raises(Ignore):
        sweep_due_schedules_task.run()


def test_sweep_due_schedules_task_calls_sync_processor(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "1")
    from core.jobs import audit_tasks

    with patch.object(
        audit_tasks,
        "process_due_schedules_once_sync",
        create=True,
    ):
        with patch(
            "core.audit.scheduler.process_due_schedules_once_sync",
            return_value={
                "ok": True,
                "triggered": 2,
                "failed": 0,
                "skipped_inactive": 0,
                "due": 2,
            },
        ) as mock_sync:
            result = audit_tasks.sweep_due_schedules_task.run()

    assert result["ok"] is True
    assert result["triggered"] == 2
    mock_sync.assert_called_once()


def test_try_enqueue_durable_tag_scan(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com/",
        audit_type="gtm",
        scan_type="tag_scan",
    )
    fake_result = SimpleNamespace(id="tag-orch-1")

    with patch(
        "core.jobs.audit_tasks.orchestrate_tag_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                task_id = scheduler.try_enqueue_durable_scheduled_scan(
                    req, "audit_tag", 20, schedule_id=7
                )

    assert task_id == "tag-orch-1"
    mock_task.delay.assert_called_once()


def test_try_enqueue_durable_page_scan(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        urls=["https://example.com", "https://example.com/a"],
        audit_depth="single",
        audit_type="launch",
        scan_type="page_scan",
    )
    fake_result = SimpleNamespace(id="page-orch-1")

    with patch(
        "core.jobs.audit_tasks.orchestrate_page_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                with patch(
                    "core.audit.page_scan.service."
                    "PageScanService._stamp_page_scan_meta"
                ):
                    task_id = scheduler.try_enqueue_durable_scheduled_scan(
                        req, "audit_abc", 99, schedule_id=5
                    )

    assert task_id == "page-orch-1"
    mock_task.delay.assert_called_once()
    args, kwargs = mock_task.delay.call_args
    assert args[0] == "audit_abc"
    assert args[1] == 99
    assert len(args[2]) == 2


def test_try_enqueue_durable_deep_scan(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        audit_depth="entire",
        audit_type="aep_websdk",
        scan_type="deep_scan",
    )
    fake_result = SimpleNamespace(id="deep-orch-9")

    with patch(
        "core.jobs.audit_tasks.orchestrate_deep_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                task_id = scheduler.try_enqueue_durable_scheduled_scan(
                    req, "audit_deep", 11, schedule_id=2
                )

    assert task_id == "deep-orch-9"
    mock_task.delay.assert_called_once()
    _args, kwargs = mock_task.delay.call_args
    assert kwargs.get("urls") is None
    assert kwargs.get("inventory_seeds") is None


def test_try_enqueue_durable_deep_scan_ignores_exclusive_urls(monkeypatch):
    """Schedule URL lists become inventory_seeds — never exclusive page seeds."""
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com/",
        urls=["https://example.com/", "https://example.com/about"],
        audit_depth="single",
        audit_type="launch",
        scan_type="deep_scan",
    )
    fake_result = SimpleNamespace(id="deep-orch-defer")

    with patch(
        "core.jobs.audit_tasks.orchestrate_deep_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                task_id = scheduler.try_enqueue_durable_scheduled_scan(
                    req, "audit_deep2", 12, schedule_id=3
                )

    assert task_id == "deep-orch-defer"
    _args, kwargs = mock_task.delay.call_args
    assert kwargs.get("urls") is None
    assert kwargs.get("inventory_seeds") == [
        "https://example.com/",
        "https://example.com/about",
    ]


def test_try_enqueue_durable_deep_scan_uses_celery_despite_inprocess_flag(
    monkeypatch,
):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "1")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="deep_scan",
        audit_depth="entire",
        audit_type="launch",
    )
    fake_result = SimpleNamespace(id="deep-orch-celery")

    with patch(
        "core.jobs.audit_tasks.orchestrate_deep_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                task_id = scheduler.try_enqueue_durable_scheduled_scan(
                    req, "audit_deep3", 13, schedule_id=4
                )

    assert task_id == "deep-orch-celery"
    mock_task.delay.assert_called_once()
    _args, kwargs = mock_task.delay.call_args
    assert kwargs.get("urls") is None


def test_try_enqueue_returns_none_when_celery_task_id_missing(monkeypatch):
    """Empty task id must not look like a successful enqueue."""
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="page_scan",
        audit_depth="single",
        audit_type="launch",
        urls=["https://example.com"],
    )

    with patch(
        "core.jobs.enqueue_scan.enqueue_scan_work",
        return_value={"ok": True, "celery_task_id": None, "scan_type": "page_scan"},
    ):
        assert (
            scheduler.try_enqueue_durable_scheduled_scan(req, "audit_empty", 9)
            is None
        )


def test_try_enqueue_returns_none_when_durable_off(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="deep_scan",
        audit_depth="entire",
    )
    assert (
        scheduler.try_enqueue_durable_scheduled_scan(req, "audit_x", 1) is None
    )


def test_try_enqueue_returns_none_when_inprocess_schedule_enabled_for_tag(
    monkeypatch,
):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "1")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="tag_scan",
        audit_depth="single",
        audit_type="launch",
    )

    assert (
        scheduler.try_enqueue_durable_scheduled_scan(req, "audit_x", 1) is None
    )


def test_try_enqueue_durable_page_scan_uses_celery_despite_inprocess_flag(
    monkeypatch,
):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "1")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        scan_type="page_scan",
        audit_depth="single",
        audit_type="launch",
    )
    fake_result = SimpleNamespace(id="page-orch-celery")

    with patch(
        "core.jobs.audit_tasks.orchestrate_page_scan_task"
    ) as mock_task:
        mock_task.delay.return_value = fake_result
        with patch(
            "core.jobs.enqueue_scan._preflight_or_block_enqueue",
            return_value=None,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                with patch(
                    "core.audit.page_scan.service."
                    "PageScanService._stamp_page_scan_meta"
                ):
                    task_id = scheduler.try_enqueue_durable_scheduled_scan(
                        req, "audit_page", 14, schedule_id=5
                    )

    assert task_id == "page-orch-celery"
    mock_task.delay.assert_called_once()


def test_claim_advances_interval_next_run():
    from core.audit.scheduler import _try_claim_due_schedule, _compute_next_run_at
    from models import utc_now

    now = utc_now()
    schedule = MagicMock()
    schedule.id = 42
    schedule.schedule_type = "interval_days"
    schedule.interval_days = 7
    schedule.next_run_at = now
    schedule.is_active = True

    result = MagicMock()
    result.rowcount = 1
    session = MagicMock()
    session.execute.return_value = result

    assert _try_claim_due_schedule(session, schedule) is True

    assert schedule.last_status == "triggering"
    assert schedule.next_run_at == now + timedelta(days=7)
    assert _compute_next_run_at(
        schedule, from_run_at=now
    ) == schedule.next_run_at
    session.execute.assert_called_once()
    session.commit.assert_called()
    session.refresh.assert_called()


def test_claim_returns_false_when_already_claimed():
    from core.audit.scheduler import _try_claim_due_schedule
    from models import utc_now

    now = utc_now()
    schedule = MagicMock()
    schedule.id = 7
    schedule.schedule_type = "once"
    schedule.next_run_at = now
    schedule.is_active = True

    result = MagicMock()
    result.rowcount = 0
    session = MagicMock()
    session.execute.return_value = result

    assert _try_claim_due_schedule(session, schedule) is False
    session.commit.assert_called()
    session.refresh.assert_called()


def test_claim_rejects_inactive_or_undated_schedule():
    from core.audit.scheduler import _try_claim_due_schedule

    session = MagicMock()
    inactive = MagicMock()
    inactive.is_active = False
    inactive.next_run_at = None
    assert _try_claim_due_schedule(session, inactive) is False
    session.execute.assert_not_called()


def test_schedule_use_inprocess_executor_helper(monkeypatch):
    from core.jobs.audit_task_config import schedule_use_inprocess_executor

    monkeypatch.delenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", raising=False)
    assert schedule_use_inprocess_executor() is False

    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "1")
    assert schedule_use_inprocess_executor() is True

    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    assert schedule_use_inprocess_executor() is False


def test_beat_schedule_registered_when_enabled(monkeypatch):
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_ENABLED", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_BEAT_SECONDS", "45")
    # Re-import config helpers; beat schedule is built at celery app import time —
    # assert the helpers and that the live app has the entry when enabled at import.
    from core.jobs.audit_task_config import (
        schedule_beat_enabled,
        schedule_beat_interval_seconds,
    )
    from core.jobs.audit_celery_app import audit_celery_app

    assert schedule_beat_enabled() is True
    assert schedule_beat_interval_seconds() == 45
    # App may have been imported earlier; still must route the sweep task.
    routes = audit_celery_app.conf.task_routes or {}
    assert "audit.sweep_due_schedules" in routes
    assert "audit.orchestrate_page_scan" in routes


def test_orchestrate_page_scan_fans_out(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    with patch.object(audit_tasks, "is_cancel_requested", return_value=False):
        with patch(
            "core.audit.deep_scan.orchestrator.prepare_durable_deep_scan",
            return_value={
                "state": "QUEUING_PAGES",
                "page_ledger": {"page_count": 2},
            },
        ):
            with patch.object(
                audit_tasks, "_top_up_page_dispatches", return_value={"dispatched": 2}
            ) as mock_top_up:
                with patch(
                    "core.audit.deep_scan.request_meta.stamp_audit_platforms",
                    return_value=True,
                ):
                    with patch.object(audit_tasks, "publish_progress_event"):
                        result = audit_tasks.orchestrate_page_scan_task.run(
                            "audit_p",
                            5,
                            ["https://example.com/", "https://example.com/a"],
                            platforms=["launch"],
                        )

    assert result["ok"] is True
    assert result["scan_type"] == "page_scan"
    mock_top_up.assert_called_once()
    assert mock_top_up.call_args.kwargs.get("platforms") == ["launch"]
    assert mock_top_up.call_args.kwargs.get("max_new_tasks") == 2


def test_to_aware_utc_for_compare_normalizes_naive_datetimes():
    from core.audit.scheduler import _to_aware_utc_for_compare

    naive = datetime(2020, 1, 1, 12, 0, 0)  # no tzinfo
    out = _to_aware_utc_for_compare(naive)

    assert out.tzinfo == timezone.utc
    assert out == naive.replace(tzinfo=timezone.utc)


def test_to_aware_utc_for_compare_allows_comparison():
    from core.audit.scheduler import _to_aware_utc_for_compare

    now = datetime(2020, 1, 2, 0, 0, 0, tzinfo=timezone.utc)
    next_run_naive = datetime(2020, 1, 1, 23, 0, 0)

    # Must not raise "can't compare offset-naive and offset-aware datetimes".
    assert _to_aware_utc_for_compare(next_run_naive) < now


def test_stamp_schedule_durable_markers_with_task_id():
    from core.audit.scheduler import _stamp_schedule_trigger_meta

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            _stamp_schedule_trigger_meta(
                audit_id=1,
                audit_session_id="sched-1",
                schedule_id=9,
                celery_task_id="task-page-1",
                mode="celery_beat_or_worker_page",
                platforms=["gtm"],
                audit_type="gtm",
            )

    tech = audit.technical_details
    assert tech["durable_orchestration"] is True
    assert tech["celery_task_id"] == "task-page-1"
    assert tech["mode"] == "celery_beat_or_worker_page"
    assert tech["schedule_trigger_mode"] == "celery_beat_or_worker_page"
    assert tech["enqueue_trigger"] == "scheduled"
    assert tech["scheduled"] is True
    assert tech["schedule_id"] == 9
    assert tech["audit_type"] == "gtm"
    assert tech["platforms"] == ["gtm"]
    assert audit.evidence_summary["durable_orchestration"] is True


@pytest.mark.parametrize(
    "raw_type,canonical",
    [
        ("launch", "launch"),
        ("adobe_launch", "launch"),
        ("gtm", "gtm"),
        ("aep_websdk", "aep_websdk"),
        ("aep", "aep_websdk"),
    ],
)
def test_stamp_schedule_persists_platform_for_all_types(raw_type, canonical):
    from core.audit.scheduler import _stamp_schedule_trigger_meta

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            _stamp_schedule_trigger_meta(
                audit_id=10,
                audit_session_id=f"sched-{raw_type}",
                schedule_id=1,
                celery_task_id="task-1",
                mode="celery_beat_or_worker_deep",
                audit_type=raw_type,
            )

    tech = audit.technical_details
    assert tech["audit_type"] == canonical
    assert tech["platforms"] == [canonical]


def test_stamp_schedule_durable_markers_without_task_id():
    from core.audit.scheduler import _stamp_schedule_trigger_meta

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            _stamp_schedule_trigger_meta(
                audit_id=2,
                audit_session_id="sched-2",
                schedule_id=3,
                celery_task_id=None,
                mode="celery_beat_or_worker_deep",
                platforms=["aep_websdk"],
            )

    tech = audit.technical_details
    assert tech["durable_orchestration"] is True
    assert tech["mode"] == "celery_beat_or_worker_deep"
    assert "celery_task_id" not in tech
    assert tech["audit_type"] == "aep_websdk"
    assert tech["platforms"] == ["aep_websdk"]
    assert audit.evidence_summary["durable_orchestration"] is True


def test_stamp_schedule_in_process_has_no_durable_markers():
    from core.audit.scheduler import _stamp_schedule_trigger_meta

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.get.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    with patch("database.get_db_session", return_value=session_cm):
        with patch("sqlalchemy.orm.attributes.flag_modified"):
            _stamp_schedule_trigger_meta(
                audit_id=3,
                audit_session_id="sched-3",
                schedule_id=1,
                mode="in_process_thread",
                audit_type="launch",
            )

    tech = audit.technical_details
    assert tech["schedule_trigger_mode"] == "in_process_thread"
    assert tech["enqueue_trigger"] == "scheduled"
    assert tech["scheduled"] is True
    assert tech["audit_type"] == "launch"
    assert tech["platforms"] == ["launch"]
    assert "durable_orchestration" not in tech
    assert "celery_task_id" not in tech
    assert "mode" not in tech
    assert "durable_orchestration" not in audit.evidence_summary


def test_concurrent_claim_only_one_winner():
    """Simulated dual-timer CAS: only the first UPDATE rowcount=1 wins."""
    from core.audit.scheduler import _try_claim_due_schedule
    from models import utc_now

    now = utc_now()
    schedule = MagicMock()
    schedule.id = 99
    schedule.project_id = 1
    schedule.audit_type = "gtm"
    schedule.scan_type = "page_scan"
    schedule.schedule_type = "interval_days"
    schedule.interval_days = 1
    schedule.next_run_at = now
    schedule.is_active = True

    winner = MagicMock()
    winner.rowcount = 1
    loser = MagicMock()
    loser.rowcount = 0

    session_a = MagicMock()
    session_a.execute.return_value = winner
    session_b = MagicMock()
    session_b.execute.return_value = loser

    assert _try_claim_due_schedule(session_a, schedule) is True
    # Second claim sees same previous next_run_at snapshot but CAS loses.
    schedule.next_run_at = now
    schedule.is_active = True
    assert _try_claim_due_schedule(session_b, schedule) is False


def test_finalize_schedule_trigger_sets_trigger_failed_on_enqueue_error():
    from core.audit.scheduler import _finalize_schedule_trigger

    schedule = MagicMock()
    schedule.id = 5
    schedule.project_id = 2
    schedule.scan_type = "page_scan"
    schedule.last_audit_session_id = None

    status = _finalize_schedule_trigger(
        schedule,
        start_result={
            "ok": False,
            "audit_session_id": "audit_fail",
            "audit_id": 88,
            "error": "page_scan_durable_enqueue_failed",
            "celery_task_id": None,
        },
    )
    assert status == "trigger_failed"
    assert schedule.last_status == "trigger_failed"
    assert schedule.last_audit_session_id == "audit_fail"


def test_finalize_schedule_trigger_sets_triggered_on_success():
    from core.audit.scheduler import _finalize_schedule_trigger

    schedule = MagicMock()
    schedule.id = 6
    schedule.project_id = 2
    schedule.scan_type = "deep_scan"

    status = _finalize_schedule_trigger(
        schedule,
        start_result={
            "ok": True,
            "audit_session_id": "audit_ok",
            "audit_id": 89,
            "celery_task_id": "celery-1",
            "error": None,
        },
    )
    assert status == "triggered"
    assert schedule.last_status == "triggered"
    assert schedule.last_audit_session_id == "audit_ok"


def test_start_scheduled_audit_stamps_and_returns_celery_success(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.audit import scheduler

    schedule = MagicMock()
    schedule.project_id = 1
    schedule.target_url = "https://example.com"
    schedule.audit_depth = "single"
    schedule.audit_type = "launch"
    schedule.id = 44
    schedule.scan_type = "page_scan"
    schedule.target_urls_json = ["https://example.com"]
    schedule.interaction_scope = None

    session = MagicMock()

    def _refresh(obj):
        obj.id = 501

    session.refresh = MagicMock(side_effect=_refresh)

    with patch.object(
        scheduler,
        "try_enqueue_durable_scheduled_scan",
        return_value="task-stamp-1",
    ):
        with patch.object(scheduler, "_dispatch_in_background") as mock_dispatch:
            result = scheduler._start_scheduled_audit(session, schedule)

    assert result["ok"] is True
    assert result["celery_task_id"] == "task-stamp-1"
    assert result["audit_session_id"].startswith("audit_")
    mock_dispatch.assert_not_called()
    created = session.add.call_args[0][0]
    tech = created.technical_details
    assert tech["scheduled"] is True
    assert tech["schedule_id"] == 44
    assert tech["enqueue_trigger"] == "scheduled"
    assert tech["scan_type"] == "page_scan"


def test_start_scheduled_audit_enqueue_fail_returns_not_ok(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.audit import scheduler

    schedule = MagicMock()
    schedule.project_id = 1
    schedule.target_url = "https://example.com"
    schedule.audit_depth = "single"
    schedule.audit_type = "gtm"
    schedule.id = 45
    schedule.scan_type = "page_scan"
    schedule.target_urls_json = None
    schedule.interaction_scope = None

    session = MagicMock()

    def _refresh(obj):
        obj.id = 502

    session.refresh = MagicMock(side_effect=_refresh)

    with patch.object(
        scheduler, "try_enqueue_durable_scheduled_scan", return_value=None
    ):
        with patch(
            "core.jobs.audit_task_config.durable_orchestration_enabled",
            return_value=True,
        ):
            with patch.object(scheduler, "_fail_scheduled_durable_enqueue") as mock_fail:
                with patch.object(
                    scheduler, "_dispatch_in_background"
                ) as mock_dispatch:
                    result = scheduler._start_scheduled_audit(session, schedule)

    assert result["ok"] is False
    assert result["error"] == "page_scan_durable_enqueue_failed"
    mock_fail.assert_called_once()
    mock_dispatch.assert_not_called()


def test_start_scheduled_audit_legacy_null_scan_type_allows_inprocess(monkeypatch):
    """Phase 03 deferred backfill: null scan_type stays legacy in-process."""
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.audit import scheduler

    schedule = MagicMock()
    schedule.project_id = 1
    schedule.target_url = "https://example.com"
    schedule.audit_depth = "single"
    schedule.audit_type = "launch"
    schedule.id = 46
    schedule.scan_type = None
    schedule.target_urls_json = None
    schedule.interaction_scope = None

    session = MagicMock()

    def _refresh(obj):
        obj.id = 503

    session.refresh = MagicMock(side_effect=_refresh)

    with patch.object(
        scheduler, "try_enqueue_durable_scheduled_scan", return_value=None
    ):
        with patch(
            "core.jobs.audit_task_config.durable_orchestration_enabled",
            return_value=True,
        ):
            with patch.object(scheduler, "_stamp_schedule_trigger_meta") as mock_stamp:
                with patch.object(
                    scheduler, "_dispatch_in_background"
                ) as mock_dispatch:
                    with patch.object(
                        scheduler, "_fail_scheduled_durable_enqueue"
                    ) as mock_fail:
                        result = scheduler._start_scheduled_audit(session, schedule)

    assert result["ok"] is True
    assert result["mode"] == "in_process_thread"
    mock_dispatch.assert_called_once()
    mock_fail.assert_not_called()
    mock_stamp.assert_called_once()
    created = session.add.call_args[0][0]
    assert created.technical_details.get("legacy_null_scan_type") is True
    assert created.technical_details.get("enqueue_trigger") == "scheduled"


def test_try_enqueue_returns_none_for_legacy_null_scan_type(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR", "0")
    from core.audit import scheduler
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    req = AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com",
        audit_depth="single",
        audit_type="launch",
    )
    assert getattr(req, "scan_type", None) in (None, "")

    with patch(
        "core.jobs.audit_enqueue_contract.enqueue_or_persist_failure"
    ) as mock_enqueue:
        assert (
            scheduler.try_enqueue_durable_scheduled_scan(req, "audit_legacy", 1)
            is None
        )
    mock_enqueue.assert_not_called()


def test_process_due_marks_trigger_failed_when_start_not_ok(monkeypatch):
    from core.audit import scheduler
    from models import utc_now

    now = utc_now()
    due = MagicMock()
    due.id = 70

    schedule = MagicMock()
    schedule.id = 70
    schedule.project_id = 1
    schedule.is_active = True
    schedule.next_run_at = now - timedelta(minutes=1)
    schedule.scan_type = "page_scan"
    schedule.audit_type = "gtm"

    project = MagicMock()
    project.is_active = True

    session = MagicMock()
    session.get.side_effect = lambda model, pk: (
        schedule if model.__name__ == "AuditScheduleDB" else project
    )
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    monkeypatch.setattr(scheduler, "Session", lambda *_a, **_k: session_cm)
    monkeypatch.setattr(scheduler, "engine", object())

    with patch(
        "db.query.audit_queries.list_due_audit_schedules", return_value=[due]
    ):
        with patch.object(scheduler, "_try_claim_due_schedule", return_value=True):
            with patch.object(
                scheduler,
                "_start_scheduled_audit",
                return_value={
                    "ok": False,
                    "audit_session_id": "audit_tf",
                    "audit_id": 9,
                    "error": "page_scan_durable_enqueue_failed",
                    "celery_task_id": None,
                },
            ):
                result = scheduler.process_due_schedules_once_sync()

    assert result["triggered"] == 0
    assert result["failed"] == 1
    assert schedule.last_status == "trigger_failed"
    assert schedule.last_audit_session_id == "audit_tf"

"""Tests for shared Celery enqueue (Tag / Page / Deep)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


@pytest.fixture
def durable_on(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")


def _request(**kwargs) -> AnalyticsPresenceAuditRequest:
    base = {
        "project_id": 1,
        "url": "https://example.com/",
        "audit_type": "gtm",
    }
    base.update(kwargs)
    return AnalyticsPresenceAuditRequest(**base)


def test_enqueue_returns_none_when_durable_off(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "0")
    from core.jobs.enqueue_scan import enqueue_scan_work

    assert (
        enqueue_scan_work(
            _request(scan_type="tag_scan"),
            "audit_test",
            1,
        )
        is None
    )


def test_enqueue_tag_scan(durable_on, monkeypatch):
    from core.jobs import enqueue_scan as mod

    fake_result = SimpleNamespace(id="tag-task-1")
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_tag_scan_task.delay",
        MagicMock(return_value=fake_result),
    )
    monkeypatch.setattr(mod, "_stamp_enqueue_meta", lambda **_kwargs: None)
    monkeypatch.setattr(
        mod,
        "_preflight_or_block_enqueue",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(mod, "_log_enqueue_crawl_event", lambda **_kwargs: None)

    result = mod.enqueue_scan_work(
        _request(scan_type="tag_scan"),
        "audit_tag_1",
        10,
        trigger="manual",
    )
    assert result is not None
    assert result["ok"] is True
    assert result["scan_type"] == "tag_scan"
    assert result["celery_task_id"] == "tag-task-1"


def test_enqueue_tag_scan_skips_celery_on_foreign_workers(durable_on, monkeypatch):
    from core.jobs import enqueue_scan as mod

    delay = MagicMock()
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_tag_scan_task.delay",
        delay,
    )
    monkeypatch.setattr(
        "core.jobs.audit_worker_health.check_enqueue_preflight",
        lambda **_kwargs: {
            "ok": False,
            "reason": "foreign_workers_on_broker: celery@1c2d308a5d2c",
            "foreign_workers": ["celery@1c2d308a5d2c"],
            "known_workers": ["audit-control@HOST"],
            "broker_url": "redis://localhost:6379/0",
        },
    )
    monkeypatch.setattr(mod, "_log_enqueue_crawl_event", lambda **_kwargs: None)

    result = mod.enqueue_scan_work(
        _request(scan_type="tag_scan"),
        "audit_tag_blocked",
        10,
        trigger="manual",
    )
    assert result is not None
    assert result["ok"] is False
    assert result["skip_celery"] is True
    assert "foreign_workers" in result["reason"]
    delay.assert_not_called()


def test_enqueue_scheduled_page_scan_bypasses_control_worker_inspect_miss(
    durable_on, monkeypatch
):
    """Beat runs on audit-control; inspect often misses self — still enqueue."""
    from core.jobs import enqueue_scan as mod

    fake_result = SimpleNamespace(id="page-sched-1")
    delay = MagicMock(return_value=fake_result)
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_page_scan_task.delay",
        delay,
    )
    monkeypatch.setattr(mod, "_stamp_enqueue_meta", lambda **_kwargs: None)
    monkeypatch.setattr(
        "core.jobs.audit_worker_health.check_enqueue_preflight",
        lambda **_kwargs: {
            "ok": False,
            "reason": (
                "no_audit_control_worker: start run-audit-worker.bat "
                "(audit-control consumes audit-orchestrator)."
            ),
            "broker_reachable": True,
            "foreign_workers": [],
            "foreign_on_orchestrator": [],
            "known_workers": [],
            "broker_url": "redis://localhost:6379/1",
        },
    )
    monkeypatch.setattr(mod, "_log_enqueue_crawl_event", lambda **_kwargs: None)
    monkeypatch.setattr(
        "core.audit.page_scan.service.PageScanService._stamp_page_scan_meta",
        staticmethod(lambda **_kwargs: None),
    )

    result = mod.enqueue_scan_work(
        _request(scan_type="page_scan", urls=["https://example.com/"]),
        "audit_page_sched",
        42,
        trigger="scheduled",
    )
    assert result is not None
    assert result["ok"] is True
    assert result["celery_task_id"] == "page-sched-1"
    delay.assert_called_once()


def test_enqueue_scheduled_page_scan_does_not_bypass_missing_page_worker(
    durable_on, monkeypatch
):
    """Scheduled control-inspect bypass must not apply to missing audit-page."""
    from core.jobs import enqueue_scan as mod

    delay = MagicMock()
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_page_scan_task.delay",
        delay,
    )
    monkeypatch.setattr(
        "core.jobs.audit_worker_health.check_enqueue_preflight",
        lambda **_kwargs: {
            "ok": False,
            "reason": (
                "no_audit_page_worker: start run-audit-worker.bat "
                "(audit-page-N consumes audit-page). Page/Deep scan cannot run."
            ),
            "broker_reachable": True,
            "foreign_workers": [],
            "foreign_on_orchestrator": [],
            "known_workers": ["audit-control@HOST"],
            "has_page_worker": False,
            "page_consumers": [],
            "broker_url": "redis://localhost:6379/1",
        },
    )
    monkeypatch.setattr(mod, "_log_enqueue_crawl_event", lambda **_kwargs: None)
    monkeypatch.setattr(
        "core.audit.page_scan.service.PageScanService._stamp_page_scan_meta",
        staticmethod(lambda **_kwargs: None),
    )

    result = mod.enqueue_scan_work(
        _request(scan_type="page_scan", urls=["https://example.com/"]),
        "audit_page_no_worker",
        850,
        trigger="scheduled",
    )
    assert result is not None
    assert result["ok"] is False
    assert result["skip_celery"] is True
    assert "no_audit_page_worker" in result["reason"]
    delay.assert_not_called()


def test_enqueue_page_scan(durable_on, monkeypatch):
    from core.jobs import enqueue_scan as mod

    fake_result = SimpleNamespace(id="page-task-1")
    delay = MagicMock(return_value=fake_result)
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_page_scan_task.delay",
        delay,
    )
    monkeypatch.setattr(mod, "_stamp_enqueue_meta", lambda **_kwargs: None)
    monkeypatch.setattr(mod, "_preflight_or_block_enqueue", lambda **_kwargs: None)
    monkeypatch.setattr(
        "core.audit.page_scan.service.PageScanService._stamp_page_scan_meta",
        staticmethod(lambda **_kwargs: None),
    )

    result = mod.enqueue_scan_work(
        _request(scan_type="page_scan", urls=["https://example.com/a"]),
        "audit_page_1",
        11,
        trigger="manual",
    )
    assert result is not None
    assert result["scan_type"] == "page_scan"
    assert result["celery_task_id"] == "page-task-1"
    delay.assert_called_once()


def test_enqueue_deep_scheduled_defers_discovery(durable_on, monkeypatch):
    from core.jobs import enqueue_scan as mod

    fake_result = SimpleNamespace(id="deep-task-1")
    delay = MagicMock(return_value=fake_result)
    monkeypatch.setattr(
        "core.jobs.audit_tasks.orchestrate_deep_scan_task.delay",
        delay,
    )
    monkeypatch.setattr(mod, "_stamp_enqueue_meta", lambda **_kwargs: None)
    monkeypatch.setattr(mod, "_preflight_or_block_enqueue", lambda **_kwargs: None)

    result = mod.enqueue_scan_work(
        _request(scan_type="deep_scan", urls=["https://example.com/seed"]),
        "audit_deep_1",
        12,
        schedule_id=99,
        trigger="scheduled",
    )
    assert result is not None
    assert result["discovery_deferred_to_celery"] is True
    kwargs = delay.call_args.kwargs
    assert kwargs.get("urls") is None
    assert kwargs.get("inventory_seeds") == ["https://example.com/seed"]


def test_orchestrate_tag_scan_task_runs_service(durable_on, monkeypatch):
    import asyncio

    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda _sid: False)
    monkeypatch.setattr(
        "core.audit.deep_scan.durable_crawl_log.make_durable_audit_logger",
        lambda *_a, **_k: MagicMock(),
    )
    monkeypatch.setattr(
        "core.audit.deep_scan.durable_crawl_log.log_durable_event",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "core.audit.page_scan.cdp_runner.run_async_with_browser_loop",
        asyncio.run,
    )

    ran = {}

    class _Svc:
        async def run_tag_scan(self, *_args, **_kwargs):
            ran["ok"] = True
            return MagicMock()

    monkeypatch.setattr(
        "core.audit.tag_scan.service.TagScanService",
        _Svc,
    )

    result = audit_tasks.orchestrate_tag_scan_task.run(
        "audit_tag_orch",
        42,
        "https://example.com/",
        platforms=["gtm"],
        project_id=1,
    )
    assert result["ok"] is True
    assert result["scan_type"] == "tag_scan"
    assert ran.get("ok") is True


def test_schedule_api_loop_default_off(monkeypatch):
    monkeypatch.delenv("AUDIT_SCHEDULE_API_LOOP_ENABLED", raising=False)
    from core.jobs.audit_task_config import schedule_api_loop_enabled

    assert schedule_api_loop_enabled() is False

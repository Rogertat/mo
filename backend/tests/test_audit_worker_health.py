"""Tests for audit worker health helper + P1 foreign-worker detection."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.jobs.audit_worker_health import (
    audit_worker_health,
    classify_audit_workers,
)


def test_audit_worker_health_shape(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    snap = audit_worker_health(inspect_workers=False)
    assert snap["app"] == "audit_deep_scan"
    assert "queues" in snap
    assert "limits" in snap
    assert "broker_url" in snap
    assert "worker_topology" in snap
    assert snap["worker_topology"]["discovery_queues"] == ["audit-discovery"]
    assert "audit-discovery" not in snap["worker_topology"]["control_queues"]
    assert snap["status"] in {"ok", "degraded"}


def test_classify_audit_workers_splits_foreign():
    classified = classify_audit_workers(
        [
            "audit-control@HOST",
            "audit-discovery@HOST",
            "audit-page-1@HOST",
            "celery@1c2d308a5d2c",
            "other@box",
        ]
    )
    assert classified["known"] == [
        "audit-control@HOST",
        "audit-discovery@HOST",
        "audit-page-1@HOST",
    ]
    assert classified["foreign"] == ["celery@1c2d308a5d2c", "other@box"]


def test_audit_worker_health_degraded_on_foreign(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")

    fake_client = MagicMock()
    fake_client.ping.return_value = True
    fake_redis = MagicMock()
    fake_redis.from_url.return_value = fake_client

    def _fake_probe(*, timeout: float = 2.0):
        return {
            "ok": True,
            "workers": ["audit-control@h", "celery@1c2d308a5d2c"],
            "known_workers": ["audit-control@h"],
            "foreign_workers": ["celery@1c2d308a5d2c"],
            "active_queues": {},
            "error": "",
        }

    with patch.dict("sys.modules", {"redis": fake_redis}):
        with patch(
            "core.jobs.audit_worker_health._probe_celery_workers",
            side_effect=_fake_probe,
        ):
            with patch(
                "core.jobs.audit_worker_health.resolve_optional_redis_url",
                return_value="redis://localhost:6379/0",
            ):
                snap = audit_worker_health(inspect_workers=True)

    assert snap["status"] == "degraded"
    assert "celery@1c2d308a5d2c" in snap["workers"]["foreign"]
    assert snap["warnings"]
    assert any("Foreign Celery worker" in w for w in snap["warnings"])


def test_check_enqueue_preflight_blocks_foreign(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_BLOCK_FOREIGN_WORKERS", "1")

    from core.jobs.audit_worker_health import check_enqueue_preflight

    with patch(
        "core.jobs.audit_worker_health.audit_worker_health",
        return_value={
            "broker_reachable": True,
            "broker_url": "redis://localhost:6379/0",
            "warnings": [],
            "workers": {
                "inspect_ok": True,
                "known": ["audit-control@HOST"],
                "foreign": ["celery@1c2d308a5d2c"],
                "active_queues": {
                    "celery@1c2d308a5d2c": ["audit-orchestrator"],
                    "audit-control@HOST": ["audit-orchestrator"],
                },
            },
        },
    ):
        result = check_enqueue_preflight()

    assert result["ok"] is False
    assert "foreign_workers_on_broker" in result["reason"]
    assert "celery@1c2d308a5d2c" in result["foreign_on_orchestrator"]


def test_collect_page_consumers_by_name_and_queue():
    from core.jobs.audit_worker_health import collect_page_consumers

    consumers = collect_page_consumers(
        ["audit-control@HOST", "audit-page-1@HOST"],
        {"audit-control@HOST": ["audit-orchestrator"]},
    )
    assert consumers == ["audit-page-1@HOST"]

    queued = collect_page_consumers(
        ["audit-control@HOST"],
        {"audit-control@HOST": ["audit-orchestrator", "audit-page"]},
    )
    assert queued == ["audit-control@HOST"]


def test_page_workers_available_from_health_snapshot():
    from core.jobs.audit_worker_health import page_workers_available

    missing = page_workers_available(
        {
            "workers": {
                "inspect_ok": True,
                "known": ["audit-control@HOST"],
                "active_queues": {
                    "audit-control@HOST": ["audit-orchestrator"],
                },
            }
        }
    )
    assert missing["inspect_ok"] is True
    assert missing["has_page_worker"] is False

    present = page_workers_available(
        {
            "workers": {
                "inspect_ok": True,
                "known": ["audit-page-2@HOST"],
                "active_queues": {},
            }
        }
    )
    assert present["has_page_worker"] is True
    assert present["page_consumers"] == ["audit-page-2@HOST"]


def test_scan_type_requires_page_worker():
    from core.jobs.audit_worker_health import scan_type_requires_page_worker

    assert scan_type_requires_page_worker("page_scan") is True
    assert scan_type_requires_page_worker("deep_scan") is True
    assert scan_type_requires_page_worker("tag_scan") is False
    assert scan_type_requires_page_worker("") is False


def test_check_enqueue_preflight_blocks_page_scan_without_page_worker(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_BLOCK_FOREIGN_WORKERS", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_CONTROL_WORKER", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_PAGE_WORKER", "1")

    from core.jobs.audit_worker_health import (
        NO_PAGE_WORKER_REASON,
        check_enqueue_preflight,
    )

    health = {
        "broker_reachable": True,
        "broker_url": "redis://localhost:6379/1",
        "warnings": [],
        "workers": {
            "inspect_ok": True,
            "known": ["audit-control@HOST"],
            "foreign": [],
            "active_queues": {
                "audit-control@HOST": ["audit-orchestrator", "audit-aggregate"],
            },
        },
    }
    with patch(
        "core.jobs.audit_worker_health.audit_worker_health",
        return_value=health,
    ):
        tag = check_enqueue_preflight(scan_type="tag_scan")
        page = check_enqueue_preflight(scan_type="page_scan")
        deep = check_enqueue_preflight(scan_type="deep_scan")

    assert tag["ok"] is True
    assert tag["has_page_worker"] is False
    assert page["ok"] is False
    assert page["reason"] == NO_PAGE_WORKER_REASON
    assert deep["ok"] is False
    assert "no_audit_page_worker" in deep["reason"]


def test_check_enqueue_preflight_page_scan_ok_with_page_worker(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_BLOCK_FOREIGN_WORKERS", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_CONTROL_WORKER", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_PAGE_WORKER", "1")

    from core.jobs.audit_worker_health import check_enqueue_preflight

    with patch(
        "core.jobs.audit_worker_health.audit_worker_health",
        return_value={
            "broker_reachable": True,
            "broker_url": "redis://localhost:6379/1",
            "warnings": [],
            "workers": {
                "inspect_ok": True,
                "known": ["audit-control@HOST", "audit-page-1@HOST"],
                "foreign": [],
                "active_queues": {
                    "audit-control@HOST": ["audit-orchestrator", "audit-aggregate"],
                    "audit-page-1@HOST": ["audit-page"],
                },
            },
        },
    ):
        result = check_enqueue_preflight(scan_type="page_scan")

    assert result["ok"] is True
    assert result["has_page_worker"] is True
    assert "audit-page-1@HOST" in result["page_consumers"]


def test_check_enqueue_preflight_ok_with_control_only(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_BLOCK_FOREIGN_WORKERS", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_CONTROL_WORKER", "1")

    from core.jobs.audit_worker_health import check_enqueue_preflight

    with patch(
        "core.jobs.audit_worker_health.audit_worker_health",
        return_value={
            "broker_reachable": True,
            "broker_url": "redis://localhost:6379/1",
            "warnings": [],
            "workers": {
                "inspect_ok": True,
                "known": ["audit-control@HOST", "audit-discovery@HOST"],
                "foreign": [],
                "active_queues": {
                    "audit-control@HOST": ["audit-orchestrator", "audit-aggregate"],
                },
            },
        },
    ):
        result = check_enqueue_preflight()

    assert result["ok"] is True
    assert result["has_control_worker"] is True


def test_purge_stale_beat_schedule_entries():
    from core.jobs.audit_celery_app import purge_stale_beat_schedule_entries

    class _Sched:
        def __init__(self):
            self.schedule = {
                "audit-sweep-due-schedules": object(),
                "audit-durable-watchdog": object(),
                "keep-me": object(),
            }
            self.synced = False

        def sync(self):
            self.synced = True

    class _Sender:
        def __init__(self):
            self.scheduler = _Sched()

    sender = _Sender()
    removed = purge_stale_beat_schedule_entries(
        sender,
        wanted_names={"audit-durable-watchdog"},
    )

    assert "audit-sweep-due-schedules" in removed
    assert "keep-me" in removed
    assert "audit-durable-watchdog" not in removed
    assert sender.scheduler.synced is True
    assert set(sender.scheduler.schedule.keys()) == {"audit-durable-watchdog"}


def test_load_backend_dotenv_points_at_backend_env():
    from core.jobs.audit_task_config import _BACKEND_ROOT, load_backend_dotenv

    path = load_backend_dotenv()
    assert path.name == ".env"
    assert path.parent == _BACKEND_ROOT

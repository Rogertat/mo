"""Tests for audit worker health helper."""

from __future__ import annotations

from core.jobs.audit_worker_health import audit_worker_health


def test_audit_worker_health_shape(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    snap = audit_worker_health()
    assert snap["app"] == "audit_deep_scan"
    assert "queues" in snap
    assert "limits" in snap
    assert "broker_url" in snap
    assert snap["status"] in {"ok", "degraded"}


def test_load_backend_dotenv_points_at_backend_env():
    from core.jobs.audit_task_config import _BACKEND_ROOT, load_backend_dotenv

    path = load_backend_dotenv()
    assert path.name == ".env"
    assert path.parent == _BACKEND_ROOT

"""Tests for audit worker health helper."""

from __future__ import annotations

from core.jobs.audit_worker_health import audit_worker_health


def test_audit_worker_health_shape(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    snap = audit_worker_health()
    assert snap["app"] == "audit_deep_scan"
    assert "queues" in snap
    assert "limits" in snap
    assert snap["status"] in {"ok", "degraded"}

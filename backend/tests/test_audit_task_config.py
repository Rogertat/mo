"""Tests for audit durable task configuration (Phase 4 / E4-S1)."""

from __future__ import annotations

from core.jobs.audit_task_config import (
    AUDIT_QUEUES,
    QUEUE_AGGREGATE,
    QUEUE_DISCOVERY,
    QUEUE_ORCHESTRATOR,
    QUEUE_PAGE,
    audit_broker_url,
    durable_orchestration_enabled,
    load_audit_task_limits,
    progress_channel,
)


def test_durable_orchestration_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    assert durable_orchestration_enabled() is False


def test_durable_orchestration_flag(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    assert durable_orchestration_enabled() is True


def test_audit_queues_match_plan():
    assert QUEUE_ORCHESTRATOR == "audit-orchestrator"
    assert QUEUE_DISCOVERY == "audit-discovery"
    assert QUEUE_PAGE == "audit-page"
    assert QUEUE_AGGREGATE == "audit-aggregate"
    assert AUDIT_QUEUES == (
        "audit-orchestrator",
        "audit-discovery",
        "audit-page",
        "audit-aggregate",
    )


def test_default_task_limits():
    limits = load_audit_task_limits()
    assert limits.orchestrator_soft == 3300
    assert limits.orchestrator_hard == 3600
    assert limits.page_soft == 105
    assert limits.page_hard == 120
    assert limits.worker_prefetch == 1
    assert limits.page_max_retries == 1


def test_broker_url_prefers_audit_specific(monkeypatch):
    monkeypatch.setenv("AUDIT_CELERY_BROKER_URL", "redis://audit-broker:6379/1")
    monkeypatch.setenv("REDIS_URL", "redis://other:6379/0")
    assert audit_broker_url() == "redis://audit-broker:6379/1"


def test_progress_channel():
    assert progress_channel("abc") == "xdr:audit:progress:abc"

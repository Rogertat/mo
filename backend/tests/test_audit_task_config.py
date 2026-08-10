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


def test_default_task_limits(monkeypatch):
    for key in (
        "AUDIT_TASK_ORCHESTRATOR_SOFT",
        "AUDIT_TASK_ORCHESTRATOR_HARD",
        "AUDIT_TASK_PAGE_SOFT",
        "AUDIT_TASK_PAGE_HARD",
        "AUDIT_TASK_WORKER_PREFETCH",
        "AUDIT_TASK_PAGE_MAX_RETRIES",
        "AUDIT_TASK_DISCOVERY_SOFT",
        "AUDIT_TASK_DISCOVERY_HARD",
        "AUDIT_TASK_VISIBILITY_TIMEOUT",
        "AUDIT_TASK_PER_DOMAIN_CONCURRENCY",
        "AUDIT_TASK_AGGREGATE_SOFT",
        "AUDIT_TASK_AGGREGATE_HARD",
    ):
        monkeypatch.delenv(key, raising=False)
    limits = load_audit_task_limits()
    assert limits.orchestrator_soft == 3300
    assert limits.orchestrator_hard == 3600
    assert limits.page_soft == 360
    assert limits.page_hard == 420
    # Visibility floors to longest hard limit (orchestrator 3600), not page 420.
    assert limits.visibility_timeout == 3600
    assert limits.worker_prefetch == 1
    assert limits.page_max_retries == 1


def test_task_limits_honor_env(monkeypatch):
    monkeypatch.setenv("AUDIT_TASK_ORCHESTRATOR_SOFT", "14400")
    monkeypatch.setenv("AUDIT_TASK_ORCHESTRATOR_HARD", "15600")
    monkeypatch.setenv("AUDIT_TASK_DISCOVERY_HARD", "7800")
    monkeypatch.setenv("AUDIT_TASK_VISIBILITY_TIMEOUT", "600")
    limits = load_audit_task_limits()
    assert limits.orchestrator_soft == 14400
    assert limits.orchestrator_hard == 15600
    # Low explicit visibility is clamped up so discover_urls is not reclaimed.
    assert limits.visibility_timeout == 15600


def test_visibility_timeout_allows_raise_above_hard(monkeypatch):
    monkeypatch.setenv("AUDIT_TASK_ORCHESTRATOR_HARD", "3600")
    monkeypatch.setenv("AUDIT_TASK_DISCOVERY_HARD", "2700")
    monkeypatch.setenv("AUDIT_TASK_VISIBILITY_TIMEOUT", "9000")
    limits = load_audit_task_limits()
    assert limits.visibility_timeout == 9000


def test_broker_url_prefers_audit_specific(monkeypatch):
    monkeypatch.setenv("AUDIT_CELERY_BROKER_URL", "redis://audit-broker:6379/1")
    monkeypatch.setenv("REDIS_URL", "redis://other:6379/0")
    assert audit_broker_url() == "redis://audit-broker:6379/1"


def test_broker_url_default_is_redis_db_zero(monkeypatch):
    from core.jobs.audit_task_config import DEFAULT_AUDIT_BROKER_URL

    monkeypatch.delenv("AUDIT_CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    assert DEFAULT_AUDIT_BROKER_URL == "redis://localhost:6379/0"
    assert audit_broker_url() == "redis://localhost:6379/0"


def test_progress_channel():
    assert progress_channel("abc") == "xdr:audit:progress:abc"

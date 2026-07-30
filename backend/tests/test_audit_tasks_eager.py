"""Eager-mode Celery task smoke tests for durable Deep Scan (Phase 4).

Skipped when Celery is not installed in the active interpreter.
"""

from __future__ import annotations

import pytest

celery = pytest.importorskip("celery")

from core.audit.deep_scan.page_ledger import clear_page_ledger
from core.audit.deep_scan.state_machine import clear_state_machine


@pytest.fixture(autouse=True)
def _eager_and_flag(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_CELERY_TASK_ALWAYS_EAGER", "1")
    clear_state_machine("eager-sess")
    clear_page_ledger("eager-sess")
    from core.jobs.audit_celery_app import audit_celery_app

    audit_celery_app.conf.task_always_eager = True
    audit_celery_app.conf.task_eager_propagates = True
    yield
    clear_state_machine("eager-sess")
    clear_page_ledger("eager-sess")


def test_orchestrate_and_scan_page_eager(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)

    result = audit_tasks.orchestrate_deep_scan_task.apply(
        args=["eager-sess", 1, "https://example.com/"],
        kwargs={"urls": ["https://example.com/", "https://example.com/about"]},
    ).get()
    assert result["ok"] is True
    assert result["page_ledger"]["page_count"] == 2

    page = audit_tasks.scan_page_task.apply(
        args=["eager-sess", 1, "", "https://example.com/"],
    ).get()
    assert page["ok"] is True
    assert page["status"] == "completed"

    page2 = audit_tasks.scan_page_task.apply(
        args=["eager-sess", 1, "", "https://example.com/about"],
    ).get()
    assert page2["ok"] is True

    agg = audit_tasks.aggregate_scan_task.apply(args=["eager-sess", 1]).get()
    assert agg["ok"] is True
    assert agg["state"]["state"] in {"COMPLETED", "PARTIAL", "FAILED"}


def test_discover_urls_task_eager(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    out = audit_tasks.discover_urls_task.apply(
        args=["eager-sess", "https://example.com/"],
        kwargs={"inventory_seeds": ["https://example.com/promo"]},
    ).get()
    assert out["ok"] is True
    assert "https://example.com/" in out["urls"]
    assert "https://example.com/promo" in out["urls"]
    assert out["enqueued"] >= 1


def test_aggregate_waits_until_ledger_drained(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    audit_tasks.orchestrate_deep_scan_task.apply(
        args=["eager-sess", 1, "https://example.com/"],
        kwargs={"urls": ["https://example.com/", "https://example.com/about"]},
    ).get()
    out = audit_tasks.aggregate_scan_task.apply(args=["eager-sess", 1]).get()
    assert out["ok"] is False
    assert out["reason"] == "ledger_not_drained"


def test_scan_page_honors_cancellation(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: True)
    out = audit_tasks.scan_page_task.apply(
        args=["eager-sess", 1, "", "https://example.com/"],
    ).get()
    assert out["ok"] is False
    assert out["reason"] == "cancelled"


def test_scan_page_runs_collection_helper(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-sess")
    ledger = get_page_ledger("eager-sess")
    ledger.enqueue_urls(["https://example.com/"])

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)
    monkeypatch.setattr(
        audit_tasks,
        "execute_page_collection",
        lambda url, platforms=None, interaction_scope=None: {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 0,
            "failed_count": 0,
            "scenarios": [],
        },
    )
    out = audit_tasks.scan_page_task.apply(
        args=["eager-sess", 1, "", "https://example.com/"],
    ).get()
    assert out["ok"] is True
    assert out["status"] == "completed"
    assert out["collection"]["mode"] == "stub_no_browser"


def test_scan_page_terminal_failure_records_dlq(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks
    from core.jobs.audit_dead_letter import clear_dead_letters, list_dead_letters
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-dlq")
    clear_dead_letters("eager-dlq")
    ledger = get_page_ledger("eager-dlq")
    ledger.enqueue_urls(["https://example.com/fail"])

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)
    monkeypatch.setattr(audit_tasks, "_is_retryable", lambda exc: False)

    def _boom(url, platforms=None, interaction_scope=None):
        raise RuntimeError("permanent failure")

    monkeypatch.setattr(audit_tasks, "execute_page_collection", _boom)
    out = audit_tasks.scan_page_task.apply(
        args=["eager-dlq", 42, "", "https://example.com/fail"],
    ).get()
    assert out["ok"] is False
    assert out.get("dead_lettered") is True
    entries = list_dead_letters("eager-dlq")
    assert any(e.url == "https://example.com/fail" for e in entries)
    clear_dead_letters("eager-dlq")
    clear_page_ledger("eager-dlq")

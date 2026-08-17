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
    from core.jobs import audit_tasks
    from core.jobs.audit_celery_app import audit_celery_app

    audit_celery_app.conf.task_always_eager = True
    audit_celery_app.conf.task_eager_propagates = True
    # Eager smoke tests use audit_id=1 without a DB row — skip durable writes.
    monkeypatch.setattr(audit_tasks, "_persist_page_result_to_db", lambda **kwargs: None)
    monkeypatch.setattr(audit_tasks, "_persist_page_collection_to_audit", lambda **kwargs: None)
    monkeypatch.setattr(audit_tasks, "persist_one_url_live", lambda **kwargs: None)
    yield
    clear_state_machine("eager-sess")
    clear_page_ledger("eager-sess")


def test_orchestrate_and_scan_page_eager(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(
        audit_tasks,
        "execute_page_collection",
        lambda url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs: {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 0,
            "failed_count": 0,
            "scenarios": [],
            "inventory": [],
        },
    )
    # Prevent orchestrate top-up from completing pages before the explicit scan_page calls.
    monkeypatch.setattr(audit_tasks, "_top_up_page_dispatches", lambda *args, **kwargs: 0)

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
    monkeypatch.setattr(audit_tasks, "_top_up_page_dispatches", lambda *args, **kwargs: 0)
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
        lambda url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs: {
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


def test_dispatch_aggregate_if_drained_delegates(monkeypatch):
    from core.jobs import audit_tasks

    called = {}

    def _fake(**kwargs):
        called.update(kwargs)
        return {"dispatched": True}

    monkeypatch.setattr(
        "core.jobs.audit_watchdog.maybe_dispatch_aggregate",
        _fake,
    )
    assert audit_tasks._dispatch_aggregate_if_drained("sess-a", 9) is True
    assert called["audit_session_id"] == "sess-a"
    assert called["audit_id"] == 9


def test_scan_page_no_lease_still_checks_aggregate(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    from core.jobs import audit_tasks
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-no-lease-agg")
    ledger = get_page_ledger("eager-no-lease-agg")
    ledger.enqueue_urls(["https://a.example/"])
    # Complete the only page so ledger is drained; a stray scan_page gets no_lease.
    leased = ledger.lease_page(url="https://a.example/", worker_id="w")
    assert leased is not None
    assert ledger.complete(leased.page_id, lease_token=leased.lease_token)

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)
    dispatched = {"n": 0}

    def _agg(session_id, audit_id, **kwargs):
        dispatched["n"] += 1
        return True

    monkeypatch.setattr(audit_tasks, "_dispatch_aggregate_if_drained", _agg)
    out = audit_tasks.scan_page_task.apply(
        args=["eager-no-lease-agg", 1, "", "https://missing.example/"],
    ).get()
    assert out["ok"] is False
    assert out["reason"] == "no_lease"
    assert dispatched["n"] == 1
    clear_page_ledger("eager-no-lease-agg")


def test_orchestrate_stamps_journeys_and_defers_empty_urls(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    from core.jobs import audit_tasks

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)

    stamped = {}

    def _stamp(**kwargs):
        stamped.update(kwargs)
        return True

    monkeypatch.setattr(
        "core.audit.deep_scan.request_meta.stamp_durable_deep_scan_request_meta",
        _stamp,
    )
    monkeypatch.setattr(
        "core.audit.deep_scan.orchestrator.prepare_durable_deep_scan",
        lambda **kwargs: {
            "durable_orchestration": True,
            "state": "DISCOVERING",
            "page_ledger": {"page_count": 0},
        },
    )
    delayed = {"discover": 0, "pages": 0}
    monkeypatch.setattr(
        audit_tasks,
        "discover_urls_task",
        type(
            "T",
            (),
            {"delay": staticmethod(lambda *a, **k: delayed.__setitem__("discover", 1))},
        )(),
    )
    monkeypatch.setattr(
        audit_tasks,
        "_top_up_page_dispatches",
        lambda *a, **k: delayed.__setitem__("pages", delayed["pages"] + 1),
    )
    monkeypatch.setattr(audit_tasks, "publish_progress_event", lambda *a, **k: True)
    monkeypatch.setattr(
        "core.audit.deep_scan.orchestrator.durable_progress_event",
        lambda *a, **k: {},
    )

    result = audit_tasks.orchestrate_deep_scan_task.apply(
        args=["sess-j", 9, "https://example.com/"],
        kwargs={
            "urls": None,
            "journeys": [{"id": "home", "steps": []}],
            "inventory_seeds": ["https://example.com/seed"],
        },
    ).get()
    assert result["ok"] is True
    assert stamped["journeys"] == [{"id": "home", "steps": []}]
    assert stamped["entry_url"] == "https://example.com/"
    assert delayed["discover"] == 1
    assert delayed["pages"] == 0


def test_scan_page_leases_target_url_not_fifo(monkeypatch):
    """Dispatched URL B must lease B even when A is first in the ledger queue."""
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    from core.jobs import audit_tasks
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-lease-order")
    ledger = get_page_ledger("eager-lease-order")
    ledger.enqueue_urls(["https://a.example/", "https://b.example/"])

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)
    monkeypatch.setattr(
        audit_tasks,
        "execute_page_collection",
        lambda url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs: {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 0,
            "failed_count": 0,
            "scenarios": [],
            "inventory": [],
        },
    )
    monkeypatch.setattr(audit_tasks, "_persist_page_result_to_db", lambda **kwargs: None)
    monkeypatch.setattr(
        audit_tasks, "_persist_page_collection_to_audit", lambda **kwargs: None
    )
    monkeypatch.setattr(audit_tasks, "persist_one_url_live", lambda **kwargs: None)

    out = audit_tasks.scan_page_task.apply(
        args=["eager-lease-order", 1, "", "https://b.example/"],
    ).get()
    assert out["ok"] is True
    assert out["url"] == "https://b.example/"
    assert out["status"] == "completed"
    snap = ledger.snapshot()
    by_url = {p.url: p.status for p in snap.pages}
    assert by_url["https://b.example/"] == "completed"
    assert by_url["https://a.example/"] == "queued"
    clear_page_ledger("eager-lease-order")


def test_scan_page_first_failure_defers_second_records_dlq(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    from core.jobs import audit_tasks
    from core.jobs.audit_dead_letter import clear_dead_letters, list_dead_letters
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-dlq")
    clear_dead_letters("eager-dlq")
    ledger = get_page_ledger("eager-dlq")
    ledger.enqueue_urls(["https://example.com/fail"])

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)

    def _boom(url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs):
        raise RuntimeError("permanent failure")

    monkeypatch.setattr(audit_tasks, "execute_page_collection", _boom)
    monkeypatch.setattr(audit_tasks, "_persist_page_result_to_db", lambda **kwargs: None)
    monkeypatch.setattr(audit_tasks, "_top_up_page_dispatches", lambda *a, **k: {})

    first = audit_tasks.scan_page_task.apply(
        args=["eager-dlq", 42, "", "https://example.com/fail"],
    ).get()
    assert first["ok"] is False
    assert first.get("deferred") is True
    assert first.get("dead_lettered") is False
    assert list_dead_letters("eager-dlq") == []
    snap = ledger.snapshot()
    # Single-page audits promote the deferred page immediately when primary drains.
    assert snap.failed_count == 0
    if snap.deferred_count:
        ledger.promote_deferred_pages()
    assert ledger.snapshot().queued_count == 1

    second = audit_tasks.scan_page_task.apply(
        args=["eager-dlq", 42, "", "https://example.com/fail"],
    ).get()
    assert second["ok"] is False
    assert second.get("dead_lettered") is True
    entries = list_dead_letters("eager-dlq")
    assert any(e.url == "https://example.com/fail" for e in entries)
    clear_dead_letters("eager-dlq")
    clear_page_ledger("eager-dlq")


def test_scan_page_budget_exceeded_defers_then_fails(monkeypatch):
    """Phase 3: page_budget_exceeded defers once, then terminal-fails."""
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    from core.jobs import audit_tasks
    from core.jobs.audit_dead_letter import clear_dead_letters, list_dead_letters
    from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger

    clear_page_ledger("eager-budget")
    clear_dead_letters("eager-budget")
    ledger = get_page_ledger("eager-budget")
    ledger.enqueue_urls(["https://example.com/slow"])

    monkeypatch.setattr(audit_tasks, "durable_orchestration_enabled", lambda: True)
    monkeypatch.setattr(audit_tasks, "is_cancel_requested", lambda session_id: False)

    def _budget_hit(url, platforms=None, interaction_scope=None, audit_logger=None, on_progress=None, **_kwargs):
        return {
            "ok": True,
            "mode": "cdp_slice",
            "url": url,
            "scenario_count": 1,
            "failed_count": 0,
            "passed_count": 0,
            "scenarios": [
                {
                    "scenario_id": "page_budget_exceeded",
                    "status": "WARN",
                    "blocked_reason": "page_budget_exceeded",
                }
            ],
            "inventory": [],
            "blocked_reason": "page_budget_exceeded",
        }

    monkeypatch.setattr(audit_tasks, "execute_page_collection", _budget_hit)
    monkeypatch.setattr(audit_tasks, "_persist_page_result_to_db", lambda **kwargs: None)
    monkeypatch.setattr(
        audit_tasks, "_persist_page_collection_to_audit", lambda **kwargs: None
    )
    monkeypatch.setattr(audit_tasks, "_top_up_page_dispatches", lambda *a, **k: {})

    first = audit_tasks.scan_page_task.apply(
        args=["eager-budget", 55, "", "https://example.com/slow"],
    ).get()
    assert first["ok"] is False
    assert first.get("deferred") is True
    assert first.get("reason") == "page_budget_deferred"
    assert first.get("dead_lettered") is False
    assert list_dead_letters("eager-budget") == []

    snap = ledger.snapshot()
    assert snap.failed_count == 0
    if snap.deferred_count:
        ledger.promote_deferred_pages()
    assert ledger.snapshot().queued_count == 1

    second = audit_tasks.scan_page_task.apply(
        args=["eager-budget", 55, "", "https://example.com/slow"],
    ).get()
    assert second["ok"] is False
    assert second.get("reason") == "page_budget_exceeded"
    assert second.get("dead_lettered") is True
    assert second.get("deferred") is False
    entries = list_dead_letters("eager-budget")
    assert any(e.url == "https://example.com/slow" for e in entries)
    clear_dead_letters("eager-budget")
    clear_page_ledger("eager-budget")


def test_collection_is_page_budget_exceeded_helper():
    from core.jobs.audit_tasks import _collection_is_page_budget_exceeded

    assert _collection_is_page_budget_exceeded(
        {"blocked_reason": "page_budget_exceeded"}
    )
    assert _collection_is_page_budget_exceeded(
        {
            "scenarios": [
                {"scenario_id": "page_budget_exceeded", "status": "WARN"}
            ]
        }
    )
    assert not _collection_is_page_budget_exceeded(
        {"ok": True, "scenarios": [{"status": "PASS"}]}
    )
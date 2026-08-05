"""Phase 13 — durable watchdog: redispatch, aggregate, deadline, domain retry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.page_ledger import (
    clear_page_ledger,
    get_page_ledger,
)
from core.jobs.audit_watchdog import (
    enforce_run_deadline,
    maybe_dispatch_aggregate,
    redispatch_queued_pages,
)


@pytest.fixture(autouse=True)
def _memory_ledger(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_page_ledger("wd-sess")
    yield
    clear_page_ledger("wd-sess")


@pytest.mark.unit
def test_watchdog_redispatches_queued_pages():
    ledger = get_page_ledger("wd-sess", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/1", "https://a.example/2"])
    # Simulate fail(requeue=True) leaving pages queued with no Celery task.
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    ledger.fail(leased.page_id, lease_token=leased.lease_token, requeue=True)

    dispatched_urls = []

    def fake_dispatch(page):
        dispatched_urls.append(page.url)
        return f"task-{page.page_id}"

    result = redispatch_queued_pages(
        audit_session_id="wd-sess",
        audit_id=9,
        cooldown_s=0.0,
        dispatch_fn=fake_dispatch,
    )
    assert result["dispatched"] >= 2
    assert "https://a.example/1" in dispatched_urls
    assert "https://a.example/2" in dispatched_urls
    snap = ledger.snapshot()
    assert all(
        p.celery_task_id for p in snap.pages if p.status == "queued"
    )


@pytest.mark.unit
def test_watchdog_triggers_aggregate_on_drain():
    ledger = get_page_ledger("wd-sess", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/done"])
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    assert ledger.complete(leased.page_id, lease_token=leased.lease_token)
    assert ledger.is_drain_complete()

    calls = []
    out = maybe_dispatch_aggregate(
        audit_session_id="wd-sess",
        audit_id=3,
        dispatch_fn=lambda: calls.append("agg"),
    )
    assert out["dispatched"] is True
    assert calls == ["agg"]
    # Second call is idempotent.
    out2 = maybe_dispatch_aggregate(
        audit_session_id="wd-sess",
        audit_id=3,
        dispatch_fn=lambda: calls.append("agg2"),
    )
    assert out2["dispatched"] is False
    assert "agg2" not in calls


@pytest.mark.unit
def test_watchdog_enforces_run_deadline(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_DEADLINE_S", "60")
    clear_page_ledger("wd-dead")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    ledger = get_page_ledger("wd-dead", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/x"])

    audit = SimpleNamespace(
        id=11,
        audit_session_id="wd-dead",
        created_date=datetime.now(timezone.utc) - timedelta(seconds=120),
        technical_details={"durable_orchestration": True},
        overall_status="RUNNING",
    )
    with patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        abort.return_value = {"ok": True}
        result = enforce_run_deadline(audit=audit)
    assert result["enforced"] is True
    assert result["reason"] == "run_deadline_exceeded"
    abort.assert_called_once()
    clear_page_ledger("wd-dead")


@pytest.mark.unit
def test_domain_busy_retries_instead_of_losing_task(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    clear_page_ledger("wd-busy")
    ledger = get_page_ledger("wd-busy", lease_ttl_seconds=120)
    ledger.enqueue_urls(["https://busy.example/p"])

    from celery.exceptions import Retry
    from core.jobs.audit_tasks import scan_page_task
    from core.jobs.domain_concurrency import reset_domain_concurrency_gate_for_tests

    reset_domain_concurrency_gate_for_tests()
    gate = MagicMock()
    gate.acquire.return_value = False  # immediate busy — no wait
    gate.release.return_value = None

    with patch(
        "core.jobs.audit_tasks.get_domain_concurrency_gate",
        return_value=gate,
    ), patch(
        "core.jobs.audit_tasks.durable_orchestration_enabled",
        return_value=True,
    ), patch(
        "core.jobs.audit_tasks.is_cancel_requested",
        return_value=False,
    ), patch(
        "core.audit.deep_scan.page_ledger.get_page_ledger",
        return_value=ledger,
    ), patch(
        "core.jobs.audit_task_config.domain_busy_retry_countdown_seconds",
        return_value=0.01,
    ):
        raised = None
        try:
            scan_page_task.run(
                "wd-busy",
                1,
                "",
                "https://busy.example/p",
            )
        except (Retry, RuntimeError) as exc:
            raised = exc
        assert raised is not None
        assert "domain_concurrency_busy" in str(raised)

    # Lease must still be held (not silently failed/dropped).
    snap = ledger.snapshot()
    assert snap.leased_count == 1
    assert snap.queued_count == 0
    reset_domain_concurrency_gate_for_tests()
    clear_page_ledger("wd-busy")

"""Tests for Deep Scan page ledger (Phase 4 / E4-S3 foundation)."""

from __future__ import annotations

from core.audit.deep_scan.frontier import FakeRedisClient
from core.audit.deep_scan.page_ledger import (
    PAGE_COMPLETED,
    RedisPageLedger,
    clear_page_ledger,
    get_page_ledger,
    page_ledger_redis_enabled,
)


def test_page_ledger_redis_follows_durable_when_unset(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    assert page_ledger_redis_enabled() is False
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    assert page_ledger_redis_enabled() is True


def test_enqueue_dedupes_and_leases(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_page_ledger("pl1")
    ledger = get_page_ledger("pl1", lease_ttl_seconds=60)
    assert ledger.enqueue_urls(
        ["https://a.example/", "https://a.example/", "https://b.example/"]
    ) == 2
    first = ledger.lease_next(worker_id="w1")
    assert first is not None
    assert first.url == "https://a.example/"
    assert first.attempt == 1
    assert ledger.complete(first.page_id, lease_token=first.lease_token) is True
    second = ledger.lease_next(worker_id="w1")
    assert second is not None
    assert ledger.fail(
        second.page_id, lease_token=second.lease_token, reason="boom"
    )
    snap = ledger.snapshot()
    assert snap.completed_count == 1
    assert snap.failed_count == 1
    assert snap.queued_count == 0


def test_stale_lease_requeues(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_page_ledger("pl2")
    ledger = get_page_ledger("pl2", lease_ttl_seconds=1)
    ledger.enqueue_urls(["https://example.com/"])
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    # Force expiry
    entry = ledger._by_id[leased.page_id]
    entry.leased_at = entry.leased_at - 10
    recovered = ledger.reconcile_stale_leases()
    assert recovered == 1
    again = ledger.lease_next(worker_id="w2")
    assert again is not None
    assert again.url == "https://example.com/"
    assert again.attempt == 2


def test_wrong_lease_token_rejected(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_page_ledger("pl3")
    ledger = get_page_ledger("pl3")
    ledger.enqueue_urls(["https://example.com/x"])
    leased = ledger.lease_next()
    assert leased is not None
    assert ledger.complete(leased.page_id, lease_token="wrong") is False
    assert ledger.complete(leased.page_id, lease_token=leased.lease_token) is True
    assert ledger.snapshot().pages[0].status == PAGE_COMPLETED


def test_redis_page_ledger_survives_restart():
    store = FakeRedisClient()
    first = RedisPageLedger("pl-redis", client=store, lease_ttl_seconds=60)
    assert first.enqueue_urls(["https://example.com/", "https://example.com/about"]) == 2
    leased = first.lease_next(worker_id="w1")
    assert leased is not None
    assert first.complete(leased.page_id, lease_token=leased.lease_token) is True

    resumed = RedisPageLedger("pl-redis", client=store, lease_ttl_seconds=60)
    snap = resumed.snapshot()
    assert snap.completed_count == 1
    assert snap.queued_count == 1
    next_page = resumed.lease_next(worker_id="w2")
    assert next_page is not None
    assert next_page.url == "https://example.com/about"

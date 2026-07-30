"""Unit tests for durable page ledger operator retry (Phase 7)."""

from __future__ import annotations

from core.audit.deep_scan.page_ledger import MemoryPageLedger, PAGE_FAILED


def test_requeue_failed_pages_returns_urls():
    ledger = MemoryPageLedger("sess-retry")
    ledger.enqueue_urls(["https://example.com/a", "https://example.com/b"])
    snap = ledger.snapshot()
    leased = ledger.lease_next(worker_id="w1")
    assert leased is not None
    ledger.fail(leased.page_id, lease_token=leased.lease_token, reason="timeout", requeue=False)

    requeued = ledger.requeue_failed_pages()
    assert requeued == [leased.url]
    after = ledger.snapshot()
    failed = [p for p in after.pages if p.status == PAGE_FAILED]
    assert failed == []
    queued = [p for p in after.pages if p.status == "queued" and p.url == leased.url]
    assert len(queued) == 1

"""Phase 13 — kill/resume smoke via watchdog redispatch (FakeRedis optional)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger
from core.jobs.audit_watchdog import (
    maybe_dispatch_aggregate,
    redispatch_queued_pages,
)


@pytest.mark.unit
def test_durable_kill_resume_via_watchdog(monkeypatch):
    """Simulate worker death mid-run: leased pages go stale → queued → redispatch → drain → aggregate."""
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    session_id = "kill-resume-20"
    clear_page_ledger(session_id)

    ledger = get_page_ledger(session_id, lease_ttl_seconds=1)
    urls = [f"https://example.com/p/{i}" for i in range(20)]
    assert ledger.enqueue_urls(urls) == 20

    # Complete first 8 pages.
    for _ in range(8):
        leased = ledger.lease_next(worker_id="w1")
        assert leased is not None
        assert ledger.complete(leased.page_id, lease_token=leased.lease_token)

    # Worker dies while holding page 9 lease — leave it leased until TTL.
    stuck = ledger.lease_next(worker_id="dead-worker")
    assert stuck is not None

    # Remaining 11 stay queued (20 - 8 completed - 1 leased).
    snap = ledger.snapshot()
    assert snap.completed_count == 8
    assert snap.leased_count == 1
    assert snap.queued_count == 11

    # Time passes: stale first-pass lease is deferred (retry at end).
    import time

    time.sleep(1.1)
    recovered = ledger.reconcile_stale_leases()
    assert recovered == 1
    snap_after = ledger.snapshot()
    assert snap_after.deferred_count == 1
    assert snap_after.queued_count == 11

    dispatched = []

    def fake_dispatch(page):
        dispatched.append(page.url)
        # Mark this specific page completed (simulate worker finishing after redispatch).
        entry = None
        for p in ledger.snapshot().pages:
            if p.page_id == page.page_id:
                entry = p
                break
        assert entry is not None
        # Force lease then complete via internal mutation for MemoryPageLedger.
        with ledger._lock:
            live = ledger._by_id[page.page_id]
            live.status = "leased"
            live.lease_token = "watchdog-test"
            live.leased_at = time.time()
        assert ledger.complete(page.page_id, lease_token="watchdog-test")
        return f"task-{page.page_id}"

    # Watchdog redispatches until drained (loop like Beat ticks).
    # Promote+dispatch happens when primary queue empties and deferred remain.
    for _ in range(30):
        if ledger.is_drain_complete():
            break
        redispatch_queued_pages(
            audit_session_id=session_id,
            audit_id=42,
            cooldown_s=0.0,
            dispatch_fn=fake_dispatch,
        )

    assert ledger.is_drain_complete()
    assert ledger.snapshot().completed_count == 20
    assert len(dispatched) >= 12

    agg_calls = []
    out = maybe_dispatch_aggregate(
        audit_session_id=session_id,
        audit_id=42,
        dispatch_fn=lambda: agg_calls.append(1),
    )
    assert out["dispatched"] is True
    assert agg_calls == [1]
    clear_page_ledger(session_id)

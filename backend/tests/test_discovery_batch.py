"""Tests for progressive discovery → page ledger batching."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from core.audit.deep_scan.discovery_batch import (
    DiscoveryBatchPublisher,
    discovery_batch_size,
)
from core.audit.deep_scan.page_ledger import clear_page_ledger, get_page_ledger
from core.audit.deep_scan.state_machine import (
    DISCOVERING,
    SCANNING_PAGES,
    clear_state_machine,
    get_state_machine,
)
from core.jobs.audit_watchdog import maybe_dispatch_aggregate


def test_discovery_batch_size_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_DISCOVERY_BATCH_SIZE", raising=False)
    assert discovery_batch_size() == 10


def test_discovery_batch_size_env(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DISCOVERY_BATCH_SIZE", "5")
    assert discovery_batch_size() == 5


def test_batch_publisher_flushes_every_ten(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    session = "batch-pub-10"
    clear_page_ledger(session)
    clear_state_machine(session)
    machine = get_state_machine(session)
    machine.transition(DISCOVERING, reason="test")

    top_ups = []

    def _top_up(session_id, audit_id, **kwargs):
        top_ups.append((session_id, audit_id, kwargs.get("max_new_tasks")))

    pub = DiscoveryBatchPublisher(
        audit_session_id=session,
        audit_id=42,
        batch_size=10,
        top_up_fn=_top_up,
    )
    urls = [f"https://example.com/p{i}" for i in range(25)]
    flushed = pub.offer(urls)
    assert flushed == 20
    assert pub.flushed_count == 20
    assert pub.flush_events == 2
    assert len(pub._pending) == 5

    leftover = pub.flush_remaining()
    assert leftover == 5
    assert pub.flushed_count == 25
    assert len(top_ups) == 3

    ledger = get_page_ledger(session)
    assert ledger.snapshot().page_count == 25
    assert machine.state == SCANNING_PAGES


def test_aggregate_blocked_while_discovery_open(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    session = "batch-agg-block"
    clear_page_ledger(session)
    ledger = get_page_ledger(session)
    ledger.enqueue_urls(["https://example.com/"])
    entry = ledger.lease_next(worker_id="w1")
    assert entry is not None
    ledger.complete(entry.page_id, lease_token=entry.lease_token)
    ledger.set_discovery_open(True)

    dispatch = MagicMock()
    out = maybe_dispatch_aggregate(
        audit_session_id=session,
        audit_id=7,
        dispatch_fn=dispatch,
    )
    assert out["dispatched"] is False
    assert out["reason"] == "discovery_open"
    dispatch.assert_not_called()

    ledger.set_discovery_open(False)
    out2 = maybe_dispatch_aggregate(
        audit_session_id=session,
        audit_id=7,
        dispatch_fn=dispatch,
    )
    assert out2["dispatched"] is True
    dispatch.assert_called_once()


def test_state_machine_allows_discovering_to_scanning():
    session = "batch-sm-scan"
    clear_state_machine(session)
    machine = get_state_machine(session)
    machine.transition(DISCOVERING, reason="start")
    snap = machine.transition(SCANNING_PAGES, reason="progressive_batch")
    assert snap.state == SCANNING_PAGES

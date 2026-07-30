"""Tests for Deep Scan discovery frontier (E3-S2)."""

from __future__ import annotations

from core.audit.deep_scan.frontier import (
    MemoryDiscoveryFrontier,
    clear_memory_frontier,
    create_frontier,
    frontier_redis_enabled,
    get_memory_frontier,
)


def test_frontier_redis_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_FRONTIER_REDIS", raising=False)
    assert frontier_redis_enabled() is False


def test_memory_frontier_enqueue_dedupes_and_leases():
    clear_memory_frontier("t1")
    fr = MemoryDiscoveryFrontier("t1")
    assert fr.enqueue(["https://a.example/", "https://a.example/", "https://b.example/"]) == 2
    assert fr.lease_next() == "https://a.example/"
    assert fr.lease_next() == "https://b.example/"
    assert fr.lease_next() is None
    fr.mark_visited("https://a.example/")
    fr.mark_failed("https://b.example/", "timeout")
    snap = fr.snapshot()
    assert snap.visited == ["https://a.example/"]
    assert snap.failed == ["https://b.example/"]
    assert "https://a.example/" in snap.discovered


def test_memory_frontier_cancel_stops_leasing():
    fr = MemoryDiscoveryFrontier("t2")
    fr.enqueue(["https://a.example/", "https://b.example/"])
    fr.cancel()
    assert fr.is_cancelled() is True
    assert fr.lease_next() is None
    assert fr.enqueue(["https://c.example/"]) == 0


def test_create_frontier_defaults_to_memory(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_FRONTIER_REDIS", raising=False)
    clear_memory_frontier("sess-x")
    fr = create_frontier("sess-x")
    assert isinstance(fr, MemoryDiscoveryFrontier)
    fr.enqueue(["https://example.com/"])
    same = get_memory_frontier("sess-x")
    assert same.lease_next() == "https://example.com/"

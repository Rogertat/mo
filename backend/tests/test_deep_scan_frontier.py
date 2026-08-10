"""Tests for Deep Scan discovery frontier (E3-S2)."""

from __future__ import annotations

from core.audit.deep_scan.frontier import (
    FakeRedisClient,
    MemoryDiscoveryFrontier,
    RedisDiscoveryFrontier,
    RedisDiscoveryFrontier as RedisFrontier,
    clear_memory_frontier,
    create_frontier,
    frontier_redis_enabled,
    get_memory_frontier,
)


def test_frontier_redis_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_FRONTIER_REDIS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    assert frontier_redis_enabled() is False


def test_frontier_redis_auto_enabled_with_durable_orchestration(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_FRONTIER_REDIS", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "true")
    assert frontier_redis_enabled() is True


def test_frontier_redis_explicit_false_overrides_durable(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "true")
    monkeypatch.setenv("AUDIT_DEEP_FRONTIER_REDIS", "false")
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
    assert snap.frontier_empty is True


def test_memory_frontier_defer_to_end_then_promote():
    clear_memory_frontier("defer-1")
    fr = MemoryDiscoveryFrontier("defer-1")
    fr.enqueue(
        [
            "https://example.com/",
            "https://example.com/bad",
            "https://example.com/ok",
        ]
    )
    home = fr.lease_next()
    assert home == "https://example.com/"
    fr.mark_visited(home)

    bad = fr.lease_next()
    assert bad == "https://example.com/bad"
    assert fr.defer_to_end(bad, "timeout") is True
    assert fr.primary_empty() is False  # ok still queued
    assert "https://example.com/bad" in fr.snapshot().deferred

    ok = fr.lease_next()
    assert ok == "https://example.com/ok"
    fr.mark_visited(ok)
    assert fr.primary_empty() is True
    assert fr.is_empty() is False

    promoted = fr.promote_deferred()
    assert promoted == ["https://example.com/bad"]
    assert fr.lease_next() == "https://example.com/bad"
    # Second failure cannot defer again — terminal fail.
    assert fr.defer_to_end("https://example.com/bad", "timeout-again") is False
    fr.mark_failed("https://example.com/bad", "timeout-again")
    assert fr.is_empty() is True
    assert "https://example.com/bad" in fr.snapshot().failed


def test_redis_frontier_defer_to_end_then_promote():
    store = FakeRedisClient()
    fr = RedisDiscoveryFrontier("defer-redis", client=store)
    fr.enqueue(["https://a.example/", "https://b.example/"])
    a = fr.lease_next()
    assert a == "https://a.example/"
    assert fr.defer_to_end(a, "nav_timeout") is True
    b = fr.lease_next()
    assert b == "https://b.example/"
    fr.mark_visited(b)
    assert fr.primary_empty() is True
    promoted = fr.promote_deferred()
    assert promoted == ["https://a.example/"]
    assert fr.lease_next() == "https://a.example/"
    fr.mark_visited("https://a.example/")
    assert fr.is_empty() is True


def test_create_frontier_defaults_to_memory(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_FRONTIER_REDIS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_memory_frontier("sess-x")
    fr = create_frontier("sess-x")
    assert isinstance(fr, MemoryDiscoveryFrontier)
    fr.enqueue(["https://example.com/"])
    same = get_memory_frontier("sess-x")
    assert same.lease_next() == "https://example.com/"


def test_redis_frontier_survives_process_restart_via_shared_client():
    """Simulate API restart: new frontier instance, same Redis/client store."""
    store = FakeRedisClient()
    session_id = "restart-sess"
    first = RedisFrontier(session_id, client=store)
    assert first.enqueue(["https://example.com/", "https://example.com/about"]) == 2
    first_url = first.lease_next()
    assert first_url == "https://example.com/"
    first.mark_visited(first_url)
    first.enqueue(["https://example.com/promo"])

    # New process / new frontier object reconnects to the same store.
    resumed = RedisDiscoveryFrontier(session_id, client=store)
    snap = resumed.snapshot()
    assert "https://example.com/" in snap.visited
    assert "https://example.com/about" in snap.queued
    assert "https://example.com/promo" in snap.queued
    assert resumed.lease_next() == "https://example.com/about"
    resumed.mark_visited("https://example.com/about")
    assert resumed.lease_next() == "https://example.com/promo"
    resumed.mark_failed("https://example.com/promo", "unreachable")
    assert resumed.is_empty() is True
    final = resumed.snapshot()
    assert final.frontier_empty is True
    assert "https://example.com/promo" in final.failed


def test_plan_path_bfs_frontier_reexport():
    store = FakeRedisClient()
    fr = create_frontier("plan-path", client=store)
    assert fr.enqueue(["https://example.com/a"]) == 1
    assert fr.lease_next() == "https://example.com/a"


def test_discovery_resume_from_frontier_snapshot_dict():
    """Simulate restore: rebuild frontier progress from a persisted snapshot dict."""
    store = FakeRedisClient()
    session_id = "snap-restore-sess"
    first = RedisFrontier(session_id, client=store)
    first.enqueue(
        [
            "https://example.com/",
            "https://example.com/about",
            "https://example.com/promo",
        ]
    )
    home = first.lease_next()
    first.mark_visited(home)
    snap = first.snapshot()
    snap_dict = {
        "discovered": list(snap.discovered),
        "queued": list(snap.queued),
        "visited": list(snap.visited),
        "failed": list(snap.failed),
        "frontier_empty": bool(snap.frontier_empty),
    }
    assert "https://example.com/" in snap_dict["visited"]
    assert "https://example.com/about" in snap_dict["queued"]
    assert "https://example.com/promo" in snap_dict["queued"]
    assert snap_dict["frontier_empty"] is False

    # New worker reconnects with same store (snapshot restore proxy).
    resumed = RedisDiscoveryFrontier(session_id, client=store)
    restored = resumed.snapshot()
    assert set(restored.visited) == set(snap_dict["visited"])
    assert set(restored.queued) == set(snap_dict["queued"])
    assert restored.frontier_empty is False

    assert resumed.lease_next() == "https://example.com/about"
    resumed.mark_visited("https://example.com/about")
    assert resumed.lease_next() == "https://example.com/promo"
    resumed.mark_visited("https://example.com/promo")
    assert resumed.is_empty() is True
    assert resumed.snapshot().frontier_empty is True

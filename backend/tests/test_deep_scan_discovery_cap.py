"""Phase 8.3 — deep-scan discovery cap scales with requested page target."""

from __future__ import annotations

from core.audit.deep_scan.cdp_bfs_crawler import DiscoveryResult, _max_pages
from core.audit.depth_limits import effective_discovery_max_pages


def test_discovery_limit_scales_with_request(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    monkeypatch.delenv("AUDIT_MAX_PAGES_PER_RUN", raising=False)
    assert effective_discovery_max_pages() == 20000
    assert _max_pages() == 20000

    # Explicit UI/schedule target wins (clamped by safety).
    assert effective_discovery_max_pages(requested_page_target=50) == 50
    assert _max_pages(requested_page_target=50) == 50
    assert effective_discovery_max_pages(requested_page_target=11000) == 11000

    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "5000")
    # No target → env default (still under safety).
    assert effective_discovery_max_pages() == 5000
    # Explicit smaller target still wins.
    assert effective_discovery_max_pages(requested_page_target=100) == 100


def test_truncated_inventory_flagged():
    """Capped frontier (not empty) must surface inventory_truncated in metadata."""
    result = DiscoveryResult(
        urls=[f"https://example.com/{i}" for i in range(200)],
        frontier_empty=False,
        inventory_truncated=True,
        discovery_max_pages=200,
    )
    meta = result.as_metadata()
    assert meta["inventory_truncated"] is True
    assert meta["discovery_max_pages"] == 200
    assert meta["bfs_frontier_empty"] is False
    # Completeness gate: never claim complete on a capped inventory.
    assert meta["frontier_empty"] is False


def test_complete_inventory_not_flagged_truncated():
    result = DiscoveryResult(
        urls=["https://example.com/"],
        frontier_empty=True,
        inventory_truncated=False,
        discovery_max_pages=200,
    )
    meta = result.as_metadata()
    assert meta["inventory_truncated"] is False
    assert meta["frontier_empty"] is True

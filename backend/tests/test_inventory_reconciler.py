"""Tests for Deep Scan inventory reconciler (E3-S4)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.audit.deep_scan.inventory_reconciler import reconcile_inventory
from core.audit.deep_scan.inventory_reconciler import collect_seed_inventory


def test_reconcile_prefers_rendered_then_appends_orphan_seeds():
    result = reconcile_inventory(
        entry_url="https://example.com/",
        rendered_urls=[
            "https://example.com/",
            "https://example.com/about",
        ],
        inventory_seeds=["https://example.com/promo"],
        sitemap_urls=["https://example.com/sitemap-only"],
        bfs_frontier_empty=True,
    )
    assert result.urls[0] == "https://example.com/"
    assert "https://example.com/about" in result.urls
    assert "https://example.com/promo" in result.urls
    assert "https://example.com/sitemap-only" in result.urls
    assert set(result.orphan_candidates) == {
        "https://example.com/promo",
        "https://example.com/sitemap-only",
    }
    assert result.source_counts["rendered_cdp"] == 2
    assert result.source_counts["inventory_seeds"] == 1
    assert result.source_counts["sitemap"] == 1
    assert result.bfs_frontier_empty is True
    meta = result.as_metadata()
    assert meta["orphan_candidate_count"] == 2
    assert meta["inventory_url_count"] == 4


def test_reconcile_without_rendered_keeps_seed_union():
    result = reconcile_inventory(
        entry_url="https://example.com",
        inventory_seeds=["https://example.com/a"],
    )
    assert result.urls[0] == "https://example.com/"
    assert "https://example.com/a" in result.urls
    assert result.orphan_candidates == []


def test_reconcile_drops_cross_domain_seeds():
    result = reconcile_inventory(
        entry_url="https://example.com",
        inventory_seeds=["https://evil.com/x", "https://example.com/ok"],
        rendered_urls=["https://example.com/"],
    )
    assert "https://evil.com/x" not in result.urls
    assert "https://example.com/ok" in result.urls


@pytest.mark.asyncio
async def test_collect_seed_inventory_includes_sitemap_and_inventory_seeds():
    with patch(
        "core.audit.deep_scan.inventory_reconciler._discover_sitemap_seed_urls",
        new_callable=AsyncMock,
        return_value=["https://example.com/sitemap-only", "https://evil.com/x"],
    ):
        sources = await collect_seed_inventory(
            entry_url="https://example.com/",
            inventory_seeds=["https://example.com/promo"],
        )
    assert sources["entry"] == ["https://example.com/"]
    assert sources["inventory_seeds"] == ["https://example.com/promo"]
    assert sources["sitemap"] == ["https://example.com/sitemap-only"]

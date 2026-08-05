from __future__ import annotations

from core.audit.deep_scan.frontier import FakeRedisClient
from core.audit.deep_scan.inventory_cache import (
    RedisInventoryCache,
    clear_inventory_cache,
    get_inventory_cache,
)


def test_inventory_cache_hits_when_inputs_match():
    clear_inventory_cache()
    cache = get_inventory_cache(force_memory=True)
    cache.store(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/sitemap.xml"],
        inventory_seeds=["https://example.com/a"],
        discovered_urls=["https://example.com/", "https://example.com/about"],
    )
    hit = cache.lookup(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/sitemap.xml"],
        inventory_seeds=["https://example.com/a"],
    )
    assert hit.hit is True
    assert hit.seed_urls == ["https://example.com/", "https://example.com/about"]


def test_inventory_cache_invalidates_on_checksum_change():
    clear_inventory_cache()
    cache = get_inventory_cache(force_memory=True)
    cache.store(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/sitemap.xml"],
        inventory_seeds=["https://example.com/a"],
        discovered_urls=["https://example.com/"],
    )
    miss = cache.lookup(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/other.xml"],
        inventory_seeds=["https://example.com/a"],
    )
    assert miss.hit is False
    assert miss.invalidation_reason == "sitemap_checksum_changed"


def test_redis_inventory_cache_roundtrip_with_fake_client():
    clear_inventory_cache()
    fake = FakeRedisClient()
    cache = get_inventory_cache(client=fake)
    assert isinstance(cache, RedisInventoryCache)
    cache.store(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/sitemap.xml"],
        inventory_seeds=["https://example.com/a"],
        discovered_urls=["https://example.com/", "https://example.com/b"],
    )
    hit = cache.lookup(
        entry_url="https://example.com/",
        policy_version="url_policy_v1",
        sitemap_urls=["https://example.com/sitemap.xml"],
        inventory_seeds=["https://example.com/a"],
    )
    assert hit.hit is True
    assert hit.seed_urls == ["https://example.com/", "https://example.com/b"]
    clear_inventory_cache()

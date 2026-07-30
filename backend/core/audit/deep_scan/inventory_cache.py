"""Incremental Deep Scan inventory cache."""

from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence
from urllib.parse import urlparse


def _checksum(values: Sequence[str]) -> str:
    normalized = [str(v or "").strip() for v in values if str(v or "").strip()]
    raw = "\n".join(sorted(normalized))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16] if raw else ""


@dataclass
class InventoryCacheEntry:
    entry_url: str
    entry_domain: str
    policy_version: str
    sitemap_checksum: str
    customer_seed_checksum: str
    crawled_at: float
    urls: List[str] = field(default_factory=list)


@dataclass
class InventoryCacheLookup:
    hit: bool
    seed_urls: List[str] = field(default_factory=list)
    invalidation_reason: str = ""


class MemoryInventoryCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: Dict[str, InventoryCacheEntry] = {}

    def lookup(
        self,
        *,
        entry_url: str,
        policy_version: str,
        sitemap_urls: Sequence[str],
        inventory_seeds: Sequence[str],
    ) -> InventoryCacheLookup:
        key = str(entry_url or "").strip()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return InventoryCacheLookup(hit=False, invalidation_reason="cache_miss")
            if entry.entry_domain != urlparse(entry_url).netloc.lower():
                return InventoryCacheLookup(hit=False, invalidation_reason="entry_domain_changed")
            if entry.policy_version != policy_version:
                return InventoryCacheLookup(hit=False, invalidation_reason="policy_version_changed")
            if entry.sitemap_checksum != _checksum(sitemap_urls):
                return InventoryCacheLookup(hit=False, invalidation_reason="sitemap_checksum_changed")
            if entry.customer_seed_checksum != _checksum(inventory_seeds):
                return InventoryCacheLookup(hit=False, invalidation_reason="inventory_seed_checksum_changed")
            return InventoryCacheLookup(hit=True, seed_urls=list(entry.urls))

    def store(
        self,
        *,
        entry_url: str,
        policy_version: str,
        sitemap_urls: Sequence[str],
        inventory_seeds: Sequence[str],
        discovered_urls: Sequence[str],
    ) -> None:
        key = str(entry_url or "").strip()
        self._entries[key] = InventoryCacheEntry(
            entry_url=key,
            entry_domain=urlparse(key).netloc.lower(),
            policy_version=policy_version,
            sitemap_checksum=_checksum(sitemap_urls),
            customer_seed_checksum=_checksum(inventory_seeds),
            crawled_at=time.time(),
            urls=[str(u or "").strip() for u in discovered_urls if str(u or "").strip()],
        )


_CACHE = MemoryInventoryCache()


def get_inventory_cache() -> MemoryInventoryCache:
    return _CACHE


def clear_inventory_cache() -> None:
    global _CACHE
    _CACHE = MemoryInventoryCache()

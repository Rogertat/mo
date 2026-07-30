"""Incremental Deep Scan inventory cache.

Supports in-memory (default) and optional Redis when
``AUDIT_DEEP_INVENTORY_CACHE_REDIS=1`` or durable orchestration is enabled.
Falls back to memory when Redis is unavailable. Public API stays compatible.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Sequence
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_url": self.entry_url,
            "entry_domain": self.entry_domain,
            "policy_version": self.policy_version,
            "sitemap_checksum": self.sitemap_checksum,
            "customer_seed_checksum": self.customer_seed_checksum,
            "crawled_at": self.crawled_at,
            "urls": list(self.urls),
        }

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "InventoryCacheEntry":
        return cls(
            entry_url=str(raw.get("entry_url") or ""),
            entry_domain=str(raw.get("entry_domain") or ""),
            policy_version=str(raw.get("policy_version") or ""),
            sitemap_checksum=str(raw.get("sitemap_checksum") or ""),
            customer_seed_checksum=str(raw.get("customer_seed_checksum") or ""),
            crawled_at=float(raw.get("crawled_at") or 0.0),
            urls=[str(u) for u in (raw.get("urls") or []) if str(u).strip()],
        )


@dataclass
class InventoryCacheLookup:
    hit: bool
    seed_urls: List[str] = field(default_factory=list)
    invalidation_reason: str = ""


class InventoryCacheProtocol(Protocol):
    def lookup(
        self,
        *,
        entry_url: str,
        policy_version: str,
        sitemap_urls: Sequence[str],
        inventory_seeds: Sequence[str],
    ) -> InventoryCacheLookup: ...

    def store(
        self,
        *,
        entry_url: str,
        policy_version: str,
        sitemap_urls: Sequence[str],
        inventory_seeds: Sequence[str],
        discovered_urls: Sequence[str],
    ) -> None: ...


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
            return _validate_entry(
                entry,
                entry_url=entry_url,
                policy_version=policy_version,
                sitemap_urls=sitemap_urls,
                inventory_seeds=inventory_seeds,
            )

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


def _validate_entry(
    entry: InventoryCacheEntry,
    *,
    entry_url: str,
    policy_version: str,
    sitemap_urls: Sequence[str],
    inventory_seeds: Sequence[str],
) -> InventoryCacheLookup:
    if entry.entry_domain != urlparse(entry_url).netloc.lower():
        return InventoryCacheLookup(hit=False, invalidation_reason="entry_domain_changed")
    if entry.policy_version != policy_version:
        return InventoryCacheLookup(hit=False, invalidation_reason="policy_version_changed")
    if entry.sitemap_checksum != _checksum(sitemap_urls):
        return InventoryCacheLookup(hit=False, invalidation_reason="sitemap_checksum_changed")
    if entry.customer_seed_checksum != _checksum(inventory_seeds):
        return InventoryCacheLookup(hit=False, invalidation_reason="inventory_seed_checksum_changed")
    return InventoryCacheLookup(hit=True, seed_urls=list(entry.urls))


class RedisInventoryCache:
    """Redis-backed inventory cache with injectable client (FakeRedis-compatible)."""

    def __init__(
        self,
        *,
        redis_url: str = "",
        client: Any = None,
        key_prefix: str = "xdr:deep_inventory",
        ttl_seconds: int = 86400,
    ) -> None:
        self.key_prefix = key_prefix
        self.ttl_seconds = ttl_seconds
        if client is not None:
            self._client = client
        else:
            import redis

            self._client = redis.from_url(
                redis_url or "redis://localhost:6379/0",
                decode_responses=True,
                socket_connect_timeout=2,
            )
            self._client.ping()

    def _key(self, entry_url: str) -> str:
        digest = hashlib.sha256(str(entry_url or "").encode("utf-8")).hexdigest()[:24]
        return f"{self.key_prefix}:{digest}"

    def lookup(
        self,
        *,
        entry_url: str,
        policy_version: str,
        sitemap_urls: Sequence[str],
        inventory_seeds: Sequence[str],
    ) -> InventoryCacheLookup:
        key = str(entry_url or "").strip()
        try:
            raw = self._client.get(self._key(key))
        except Exception as exc:
            logger.debug("inventory cache redis get failed: %s", exc)
            return InventoryCacheLookup(hit=False, invalidation_reason="redis_error")
        if not raw:
            return InventoryCacheLookup(hit=False, invalidation_reason="cache_miss")
        try:
            entry = InventoryCacheEntry.from_dict(json.loads(raw))
        except Exception:
            return InventoryCacheLookup(hit=False, invalidation_reason="cache_corrupt")
        return _validate_entry(
            entry,
            entry_url=entry_url,
            policy_version=policy_version,
            sitemap_urls=sitemap_urls,
            inventory_seeds=inventory_seeds,
        )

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
        entry = InventoryCacheEntry(
            entry_url=key,
            entry_domain=urlparse(key).netloc.lower(),
            policy_version=policy_version,
            sitemap_checksum=_checksum(sitemap_urls),
            customer_seed_checksum=_checksum(inventory_seeds),
            crawled_at=time.time(),
            urls=[str(u or "").strip() for u in discovered_urls if str(u or "").strip()],
        )
        payload = json.dumps(entry.to_dict(), ensure_ascii=False)
        redis_key = self._key(key)
        try:
            # FakeRedis and redis-py both accept set(key, value); ex is optional.
            try:
                self._client.set(redis_key, payload, ex=self.ttl_seconds)
            except TypeError:
                self._client.set(redis_key, payload)
                if hasattr(self._client, "expire"):
                    self._client.expire(redis_key, self.ttl_seconds)
        except Exception as exc:
            logger.debug("inventory cache redis set failed: %s", exc)


def env_inventory_cache_redis_enabled() -> bool:
    """Prefer explicit AUDIT_DEEP_INVENTORY_CACHE_REDIS; else follow durable orch."""
    import os

    explicit = os.getenv("AUDIT_DEEP_INVENTORY_CACHE_REDIS")
    if explicit is not None and str(explicit).strip():
        return str(explicit).strip().lower() in ("1", "true", "yes", "on")
    try:
        from env_defaults import env_audit_deep_durable_orchestration_enabled

        return bool(env_audit_deep_durable_orchestration_enabled())
    except Exception:
        return False


_CACHE: Any = MemoryInventoryCache()


def get_inventory_cache(*, client: Any = None, force_memory: bool = False) -> Any:
    """Return the process inventory cache (memory or Redis).

    ``client`` injects a FakeRedis / redis client for tests. When Redis is
    requested but unavailable, falls back to memory.
    """
    global _CACHE
    if force_memory:
        if not isinstance(_CACHE, MemoryInventoryCache):
            _CACHE = MemoryInventoryCache()
        return _CACHE
    if client is not None:
        _CACHE = RedisInventoryCache(client=client)
        return _CACHE
    if env_inventory_cache_redis_enabled():
        if isinstance(_CACHE, RedisInventoryCache):
            return _CACHE
        try:
            import os

            redis_url = (
                os.getenv("AUDIT_DEEP_INVENTORY_CACHE_REDIS_URL")
                or os.getenv("REDIS_URL")
                or "redis://localhost:6379/0"
            )
            _CACHE = RedisInventoryCache(redis_url=redis_url)
            return _CACHE
        except Exception as exc:
            logger.warning("Deep inventory Redis cache unavailable; using memory: %s", exc)
            _CACHE = MemoryInventoryCache()
            return _CACHE
    if not isinstance(_CACHE, MemoryInventoryCache):
        _CACHE = MemoryInventoryCache()
    return _CACHE


def clear_inventory_cache() -> None:
    global _CACHE
    _CACHE = MemoryInventoryCache()

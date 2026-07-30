"""Deep Scan discovery frontier (Phase 3 / E3-S2).

In-memory by default (process-local). Optional Redis backend when REDIS_URL is set
and ``AUDIT_DEEP_FRONTIER_REDIS=1``. Does not change default Deep Scan behavior.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol, Set

logger = logging.getLogger(__name__)

STATE_QUEUED = "queued"
STATE_LEASED = "leased"
STATE_VISITED = "visited"
STATE_FAILED = "failed"
STATE_EXCLUDED = "excluded"


def frontier_redis_enabled() -> bool:
    return os.getenv("AUDIT_DEEP_FRONTIER_REDIS", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _redis_url() -> Optional[str]:
    for var in ("REDIS_URL", "CELERY_BROKER_URL", "BROKER_URL"):
        value = (os.getenv(var) or "").strip()
        if value.startswith("redis://"):
            return value
    return None


@dataclass
class FrontierSnapshot:
    queued: List[str] = field(default_factory=list)
    leased: List[str] = field(default_factory=list)
    visited: List[str] = field(default_factory=list)
    failed: List[str] = field(default_factory=list)
    excluded: List[str] = field(default_factory=list)
    cancelled: bool = False

    @property
    def discovered(self) -> List[str]:
        """Stable union for inventory (visited + queued + leased + failed)."""
        seen: Set[str] = set()
        out: List[str] = []
        for group in (self.visited, self.queued, self.leased, self.failed):
            for url in group:
                if url in seen:
                    continue
                seen.add(url)
                out.append(url)
        return out


class DiscoveryFrontier(Protocol):
    def enqueue(self, urls: List[str]) -> int: ...
    def lease_next(self) -> Optional[str]: ...
    def mark_visited(self, url: str) -> None: ...
    def mark_failed(self, url: str, reason: str = "") -> None: ...
    def mark_excluded(self, url: str, reason: str = "") -> None: ...
    def cancel(self) -> None: ...
    def is_cancelled(self) -> bool: ...
    def is_empty(self) -> bool: ...
    def snapshot(self) -> FrontierSnapshot: ...


class MemoryDiscoveryFrontier:
    """Process-local frontier suitable for single-worker discovery and unit tests."""

    def __init__(self, session_id: str, *, ttl_seconds: int = 86400) -> None:
        self.session_id = session_id
        self.ttl_seconds = ttl_seconds
        self._created_at = time.time()
        self._lock = threading.Lock()
        self._queue: List[str] = []
        self._seen: Set[str] = set()
        self._leased: Set[str] = set()
        self._visited: List[str] = []
        self._failed: Dict[str, str] = {}
        self._excluded: Dict[str, str] = {}
        self._cancelled = False

    def enqueue(self, urls: List[str]) -> int:
        added = 0
        with self._lock:
            if self._cancelled:
                return 0
            for raw in urls:
                url = str(raw or "").strip()
                if not url or url in self._seen:
                    continue
                self._seen.add(url)
                self._queue.append(url)
                added += 1
        return added

    def lease_next(self) -> Optional[str]:
        with self._lock:
            if self._cancelled:
                return None
            while self._queue:
                url = self._queue.pop(0)
                if url in self._visited or url in self._failed or url in self._excluded:
                    continue
                self._leased.add(url)
                return url
            return None

    def mark_visited(self, url: str) -> None:
        with self._lock:
            self._leased.discard(url)
            if url not in self._visited:
                self._visited.append(url)

    def mark_failed(self, url: str, reason: str = "") -> None:
        with self._lock:
            self._leased.discard(url)
            self._failed[url] = reason or "failed"

    def mark_excluded(self, url: str, reason: str = "") -> None:
        with self._lock:
            self._leased.discard(url)
            self._excluded[url] = reason or "excluded"
            self._seen.add(url)

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            self._queue.clear()
            self._leased.clear()

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def is_empty(self) -> bool:
        with self._lock:
            return not self._queue and not self._leased

    def snapshot(self) -> FrontierSnapshot:
        with self._lock:
            return FrontierSnapshot(
                queued=list(self._queue),
                leased=sorted(self._leased),
                visited=list(self._visited),
                failed=sorted(self._failed.keys()),
                excluded=sorted(self._excluded.keys()),
                cancelled=self._cancelled,
            )


_MEMORY_FRONTIERS: Dict[str, MemoryDiscoveryFrontier] = {}
_MEMORY_LOCK = threading.Lock()


def get_memory_frontier(session_id: str) -> MemoryDiscoveryFrontier:
    key = str(session_id or "").strip() or "default"
    with _MEMORY_LOCK:
        frontier = _MEMORY_FRONTIERS.get(key)
        if frontier is None:
            frontier = MemoryDiscoveryFrontier(key)
            _MEMORY_FRONTIERS[key] = frontier
        return frontier


def clear_memory_frontier(session_id: str) -> None:
    key = str(session_id or "").strip() or "default"
    with _MEMORY_LOCK:
        _MEMORY_FRONTIERS.pop(key, None)


class RedisDiscoveryFrontier:
    """Redis-backed frontier (optional). Falls back to memory on connection errors."""

    def __init__(self, session_id: str, redis_url: str, *, ttl_seconds: int = 86400) -> None:
        import redis

        self.session_id = session_id
        self.ttl_seconds = ttl_seconds
        self._prefix = f"xdr:deep_frontier:{session_id}"
        self._client = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=2)
        self._client.ping()

    def _key(self, name: str) -> str:
        return f"{self._prefix}:{name}"

    def _touch(self) -> None:
        for name in ("queue", "seen", "leased", "visited", "failed", "excluded", "meta"):
            try:
                self._client.expire(self._key(name), self.ttl_seconds)
            except Exception:
                pass

    def enqueue(self, urls: List[str]) -> int:
        added = 0
        for raw in urls:
            url = str(raw or "").strip()
            if not url:
                continue
            # SADD returns 1 if newly added to the seen set.
            if self._client.sadd(self._key("seen"), url) == 1:
                self._client.rpush(self._key("queue"), url)
                added += 1
        if added:
            self._touch()
        return added

    def lease_next(self) -> Optional[str]:
        if self.is_cancelled():
            return None
        url = self._client.lpop(self._key("queue"))
        if not url:
            return None
        self._client.sadd(self._key("leased"), url)
        self._touch()
        return url

    def mark_visited(self, url: str) -> None:
        self._client.srem(self._key("leased"), url)
        self._client.rpush(self._key("visited"), url)
        self._touch()

    def mark_failed(self, url: str, reason: str = "") -> None:
        self._client.srem(self._key("leased"), url)
        self._client.hset(self._key("failed"), url, reason or "failed")
        self._touch()

    def mark_excluded(self, url: str, reason: str = "") -> None:
        self._client.srem(self._key("leased"), url)
        self._client.hset(self._key("excluded"), url, reason or "excluded")
        self._client.sadd(self._key("seen"), url)
        self._touch()

    def cancel(self) -> None:
        self._client.hset(self._key("meta"), "cancelled", "1")
        self._client.delete(self._key("queue"))
        self._client.delete(self._key("leased"))
        self._touch()

    def is_cancelled(self) -> bool:
        return self._client.hget(self._key("meta"), "cancelled") == "1"

    def is_empty(self) -> bool:
        return (
            int(self._client.llen(self._key("queue")) or 0) == 0
            and int(self._client.scard(self._key("leased")) or 0) == 0
        )

    def snapshot(self) -> FrontierSnapshot:
        return FrontierSnapshot(
            queued=list(self._client.lrange(self._key("queue"), 0, -1) or []),
            leased=sorted(self._client.smembers(self._key("leased")) or []),
            visited=list(self._client.lrange(self._key("visited"), 0, -1) or []),
            failed=sorted((self._client.hkeys(self._key("failed")) or [])),
            excluded=sorted((self._client.hkeys(self._key("excluded")) or [])),
            cancelled=self.is_cancelled(),
        )


def create_frontier(session_id: str) -> DiscoveryFrontier:
    """Create the best available frontier for a discovery session."""
    if frontier_redis_enabled():
        url = _redis_url()
        if url:
            try:
                return RedisDiscoveryFrontier(session_id, url)
            except Exception as exc:
                logger.warning(
                    "Redis frontier unavailable (%s); using in-memory frontier", exc
                )
    return get_memory_frontier(session_id)

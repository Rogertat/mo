"""Deep Scan discovery frontier (Phase 3 / E3-S2).

In-memory by default (process-local). Redis backend when
``AUDIT_DEEP_FRONTIER_REDIS=1`` or durable orchestration is enabled and a
``REDIS_URL`` is available. Frontier state survives process restart for the
Redis / injectable-client backends.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Set

logger = logging.getLogger(__name__)

STATE_QUEUED = "queued"
STATE_LEASED = "leased"
STATE_VISITED = "visited"
STATE_FAILED = "failed"
STATE_EXCLUDED = "excluded"
STATE_DEFERRED = "deferred"
DEFER_REASON_PREFIX = "deferred_retry:"


def _env_flag(name: str) -> Optional[bool]:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return None
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def frontier_redis_enabled() -> bool:
    """Redis frontier for discovery state.

    Explicit ``AUDIT_DEEP_FRONTIER_REDIS`` wins. Otherwise auto-enable when
    durable Deep Scan orchestration is on (Phase 4 path needs restart survival).
    """
    try:
        from env_defaults import env_audit_deep_frontier_redis_enabled

        return bool(env_audit_deep_frontier_redis_enabled())
    except Exception:
        explicit = _env_flag("AUDIT_DEEP_FRONTIER_REDIS")
        if explicit is not None:
            return explicit
        return False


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
    deferred: List[str] = field(default_factory=list)
    cancelled: bool = False

    @property
    def discovered(self) -> List[str]:
        """Stable union for inventory (visited + queued + leased + failed + deferred)."""
        seen: Set[str] = set()
        out: List[str] = []
        for group in (
            self.visited,
            self.queued,
            self.leased,
            self.failed,
            self.deferred,
        ):
            for url in group:
                if url in seen:
                    continue
                seen.add(url)
                out.append(url)
        return out

    @property
    def frontier_empty(self) -> bool:
        return not self.queued and not self.leased and not self.deferred

    def as_dict(self) -> Dict[str, Any]:
        return {
            "queued": list(self.queued),
            "leased": list(self.leased),
            "visited": list(self.visited),
            "failed": list(self.failed),
            "excluded": list(self.excluded),
            "deferred": list(self.deferred),
            "cancelled": self.cancelled,
            "frontier_empty": self.frontier_empty,
            "discovered_count": len(self.discovered),
        }


class DiscoveryFrontier(Protocol):
    def enqueue(self, urls: List[str]) -> int: ...
    def lease_next(self) -> Optional[str]: ...
    def mark_visited(self, url: str) -> None: ...
    def mark_failed(self, url: str, reason: str = "") -> None: ...
    def mark_excluded(self, url: str, reason: str = "") -> None: ...
    def defer_to_end(self, url: str, reason: str = "") -> bool: ...
    def promote_deferred(self) -> List[str]: ...
    def deferred_reasons(self) -> Dict[str, str]: ...
    def cancel(self) -> None: ...
    def is_cancelled(self) -> bool: ...
    def is_empty(self) -> bool: ...
    def primary_empty(self) -> bool: ...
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
        self._deferred: Dict[str, str] = {}
        self._deferred_order: List[str] = []
        self._retry_once: Set[str] = set()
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
                if (
                    url in self._visited
                    or url in self._failed
                    or url in self._excluded
                    or url in self._deferred
                ):
                    continue
                self._leased.add(url)
                return url
            return None

    def mark_visited(self, url: str) -> None:
        with self._lock:
            self._leased.discard(url)
            self._deferred.pop(url, None)
            if url in self._deferred_order:
                self._deferred_order = [
                    u for u in self._deferred_order if u != url
                ]
            if url not in self._visited:
                self._visited.append(url)

    def mark_failed(self, url: str, reason: str = "") -> None:
        with self._lock:
            self._leased.discard(url)
            self._deferred.pop(url, None)
            if url in self._deferred_order:
                self._deferred_order = [
                    u for u in self._deferred_order if u != url
                ]
            self._failed[url] = reason or "failed"

    def mark_excluded(self, url: str, reason: str = "") -> None:
        with self._lock:
            self._leased.discard(url)
            self._deferred.pop(url, None)
            if url in self._deferred_order:
                self._deferred_order = [
                    u for u in self._deferred_order if u != url
                ]
            self._excluded[url] = reason or "excluded"
            self._seen.add(url)

    def defer_to_end(self, url: str, reason: str = "") -> bool:
        """Park a first-pass failure until the primary queue drains (retry last)."""
        with self._lock:
            key = str(url or "").strip()
            if not key:
                return False
            if key in self._visited or key in self._failed or key in self._excluded:
                return False
            if key in self._retry_once:
                # Already used the end-of-pass retry — caller should mark_failed.
                return False
            self._leased.discard(key)
            self._seen.add(key)
            detail = str(reason or "failed").strip() or "failed"
            self._deferred[key] = f"{DEFER_REASON_PREFIX}{detail}"
            if key in self._deferred_order:
                self._deferred_order = [
                    u for u in self._deferred_order if u != key
                ]
            self._deferred_order.append(key)
            return True

    def promote_deferred(self) -> List[str]:
        """Move deferred URLs to the primary queue for one end-of-pass retry."""
        promoted: List[str] = []
        with self._lock:
            if self._cancelled:
                return []
            for url in list(self._deferred_order):
                if url not in self._deferred:
                    continue
                if url in self._visited or url in self._failed or url in self._excluded:
                    self._deferred.pop(url, None)
                    continue
                self._deferred.pop(url, None)
                self._retry_once.add(url)
                self._queue.append(url)
                promoted.append(url)
            self._deferred_order = []
        return promoted

    def deferred_reasons(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._deferred)

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            self._queue.clear()
            self._leased.clear()
            self._deferred.clear()
            self._deferred_order.clear()

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancelled

    def is_empty(self) -> bool:
        with self._lock:
            return (
                not self._queue
                and not self._leased
                and not self._deferred
            )

    def primary_empty(self) -> bool:
        """True when the primary queue is drained (deferred may still remain)."""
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
                deferred=list(self._deferred_order),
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


class FakeRedisClient:
    """Minimal Redis stand-in for unit tests (restart-survival without a broker)."""

    def __init__(self) -> None:
        self._hashes: Dict[str, Dict[str, str]] = {}
        self._sets: Dict[str, Set[str]] = {}
        self._lists: Dict[str, List[str]] = {}
        self._ttls: Dict[str, int] = {}

    def ping(self) -> bool:
        return True

    def expire(self, key: str, ttl: int) -> bool:
        self._ttls[key] = int(ttl)
        return True

    def sadd(self, key: str, *members: str) -> int:
        bucket = self._sets.setdefault(key, set())
        added = 0
        for member in members:
            if member not in bucket:
                bucket.add(member)
                added += 1
        return added

    def srem(self, key: str, *members: str) -> int:
        bucket = self._sets.setdefault(key, set())
        removed = 0
        for member in members:
            if member in bucket:
                bucket.remove(member)
                removed += 1
        return removed

    def smembers(self, key: str) -> Set[str]:
        return set(self._sets.get(key) or set())

    def scard(self, key: str) -> int:
        return len(self._sets.get(key) or set())

    def sismember(self, key: str, member: str) -> bool:
        return member in (self._sets.get(key) or set())

    def rpush(self, key: str, *values: str) -> int:
        bucket = self._lists.setdefault(key, [])
        bucket.extend(values)
        return len(bucket)

    def lpop(self, key: str) -> Optional[str]:
        bucket = self._lists.get(key) or []
        if not bucket:
            return None
        value = bucket.pop(0)
        self._lists[key] = bucket
        return value

    def lrange(self, key: str, start: int, end: int) -> List[str]:
        bucket = list(self._lists.get(key) or [])
        if end == -1:
            return bucket[start:]
        return bucket[start : end + 1]

    def llen(self, key: str) -> int:
        return len(self._lists.get(key) or [])

    def hset(self, key: str, field: str = None, value: str = None, mapping: Dict[str, str] = None) -> int:
        bucket = self._hashes.setdefault(key, {})
        if mapping:
            bucket.update({str(k): str(v) for k, v in mapping.items()})
            return len(mapping)
        bucket[str(field)] = str(value)
        return 1

    def hget(self, key: str, field: str) -> Optional[str]:
        return (self._hashes.get(key) or {}).get(field)

    def hkeys(self, key: str) -> List[str]:
        return list((self._hashes.get(key) or {}).keys())

    def hlen(self, key: str) -> int:
        return len(self._hashes.get(key) or {})

    def hdel(self, key: str, *fields: str) -> int:
        bucket = self._hashes.get(key) or {}
        removed = 0
        for field in fields:
            if field in bucket:
                del bucket[field]
                removed += 1
        if key in self._hashes and not bucket:
            del self._hashes[key]
        elif key in self._hashes:
            self._hashes[key] = bucket
        return removed

    def hgetall(self, key: str) -> Dict[str, str]:
        return dict(self._hashes.get(key) or {})

    def set(self, key: str, value: str, ex: int = None) -> bool:
        self._hashes.setdefault("__strings__", {})[str(key)] = str(value)
        if ex is not None:
            self._ttls[str(key)] = int(ex)
        return True

    def get(self, key: str) -> Optional[str]:
        return (self._hashes.get("__strings__") or {}).get(str(key))

    def delete(self, *keys: str) -> int:
        removed = 0
        strings = self._hashes.get("__strings__") or {}
        for key in keys:
            existed = False
            if key in strings:
                del strings[key]
                existed = True
            for store in (self._hashes, self._sets, self._lists, self._ttls):
                if key in store:
                    del store[key]
                    existed = True
            if existed:
                removed += 1
        return removed


class RedisDiscoveryFrontier:
    """Redis-backed frontier. Accepts an injectable client for tests/restart harnesses."""

    def __init__(
        self,
        session_id: str,
        redis_url: str = "",
        *,
        ttl_seconds: int = 86400,
        client: Any = None,
    ) -> None:
        self.session_id = session_id
        self.ttl_seconds = ttl_seconds
        self._prefix = f"xdr:deep_frontier:{session_id}"
        if client is not None:
            self._client = client
        else:
            from core.jobs.audit_task_config import make_redis_client

            self._client = make_redis_client(redis_url)
            if self._client is None:
                raise RuntimeError("Redis URL required for RedisFrontier")
            self._client.ping()

    def _key(self, name: str) -> str:
        return f"{self._prefix}:{name}"

    def _touch(self) -> None:
        for name in (
            "queue",
            "seen",
            "leased",
            "visited",
            "failed",
            "excluded",
            "deferred",
            "deferred_order",
            "retry_once",
            "meta",
        ):
            try:
                self._client.expire(self._key(name), self.ttl_seconds)
            except Exception:
                pass

    def _terminal(self, url: str) -> bool:
        failed = set(self._client.hkeys(self._key("failed")) or [])
        excluded = set(self._client.hkeys(self._key("excluded")) or [])
        deferred = set(self._client.hkeys(self._key("deferred")) or [])
        visited = set(self._client.lrange(self._key("visited"), 0, -1) or [])
        return (
            url in failed
            or url in excluded
            or url in visited
            or url in deferred
        )

    def enqueue(self, urls: List[str]) -> int:
        if self.is_cancelled():
            return 0
        added = 0
        for raw in urls:
            url = str(raw or "").strip()
            if not url:
                continue
            if self._client.sadd(self._key("seen"), url) == 1:
                self._client.rpush(self._key("queue"), url)
                added += 1
        if added:
            self._touch()
        return added

    def lease_next(self) -> Optional[str]:
        if self.is_cancelled():
            return None
        while True:
            url = self._client.lpop(self._key("queue"))
            if not url:
                return None
            if self._terminal(url):
                continue
            self._client.sadd(self._key("leased"), url)
            self._touch()
            return url

    def mark_visited(self, url: str) -> None:
        self._client.srem(self._key("leased"), url)
        try:
            self._client.hdel(self._key("deferred"), url)
        except Exception:
            pass
        self._remove_from_deferred_order(url)
        visited = set(self._client.lrange(self._key("visited"), 0, -1) or [])
        if url not in visited:
            self._client.rpush(self._key("visited"), url)
        self._touch()

    def mark_failed(self, url: str, reason: str = "") -> None:
        self._client.srem(self._key("leased"), url)
        try:
            self._client.hdel(self._key("deferred"), url)
        except Exception:
            pass
        self._remove_from_deferred_order(url)
        self._client.hset(self._key("failed"), url, reason or "failed")
        self._touch()

    def mark_excluded(self, url: str, reason: str = "") -> None:
        self._client.srem(self._key("leased"), url)
        try:
            self._client.hdel(self._key("deferred"), url)
        except Exception:
            pass
        self._remove_from_deferred_order(url)
        self._client.hset(self._key("excluded"), url, reason or "excluded")
        self._client.sadd(self._key("seen"), url)
        self._touch()

    def _remove_from_deferred_order(self, url: str) -> None:
        order = list(self._client.lrange(self._key("deferred_order"), 0, -1) or [])
        if url not in order:
            return
        self._client.delete(self._key("deferred_order"))
        for item in order:
            if item != url:
                self._client.rpush(self._key("deferred_order"), item)

    def defer_to_end(self, url: str, reason: str = "") -> bool:
        key = str(url or "").strip()
        if not key or self.is_cancelled():
            return False
        if self._client.sismember(self._key("retry_once"), key):
            return False
        if key in set(self._client.lrange(self._key("visited"), 0, -1) or []):
            return False
        if key in set(self._client.hkeys(self._key("failed")) or []):
            return False
        if key in set(self._client.hkeys(self._key("excluded")) or []):
            return False
        self._client.srem(self._key("leased"), key)
        self._client.sadd(self._key("seen"), key)
        detail = str(reason or "failed").strip() or "failed"
        self._client.hset(
            self._key("deferred"), key, f"{DEFER_REASON_PREFIX}{detail}"
        )
        self._remove_from_deferred_order(key)
        self._client.rpush(self._key("deferred_order"), key)
        self._touch()
        return True

    def promote_deferred(self) -> List[str]:
        if self.is_cancelled():
            return []
        order = list(self._client.lrange(self._key("deferred_order"), 0, -1) or [])
        promoted: List[str] = []
        self._client.delete(self._key("deferred_order"))
        for url in order:
            reason = self._client.hget(self._key("deferred"), url)
            if reason is None:
                continue
            try:
                self._client.hdel(self._key("deferred"), url)
            except Exception:
                pass
            if url in set(self._client.lrange(self._key("visited"), 0, -1) or []):
                continue
            if url in set(self._client.hkeys(self._key("failed")) or []):
                continue
            self._client.sadd(self._key("retry_once"), url)
            self._client.rpush(self._key("queue"), url)
            promoted.append(url)
        if promoted:
            self._touch()
        return promoted

    def deferred_reasons(self) -> Dict[str, str]:
        try:
            raw = self._client.hgetall(self._key("deferred"))
            if isinstance(raw, dict):
                return {str(k): str(v) for k, v in raw.items()}
        except Exception:
            pass
        out: Dict[str, str] = {}
        for field in self._client.hkeys(self._key("deferred")) or []:
            val = self._client.hget(self._key("deferred"), field)
            out[str(field)] = str(val or "")
        return out

    def cancel(self) -> None:
        self._client.hset(self._key("meta"), "cancelled", "1")
        self._client.delete(self._key("queue"))
        self._client.delete(self._key("leased"))
        self._client.delete(self._key("deferred"))
        self._client.delete(self._key("deferred_order"))
        self._touch()

    def is_cancelled(self) -> bool:
        return self._client.hget(self._key("meta"), "cancelled") == "1"

    def is_empty(self) -> bool:
        return (
            int(self._client.llen(self._key("queue")) or 0) == 0
            and int(self._client.scard(self._key("leased")) or 0) == 0
            and int(self._client.hlen(self._key("deferred")) or 0) == 0
        )

    def primary_empty(self) -> bool:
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
            deferred=list(
                self._client.lrange(self._key("deferred_order"), 0, -1) or []
            ),
            cancelled=self.is_cancelled(),
        )


def create_frontier(
    session_id: str,
    *,
    client: Any = None,
    redis_url: Optional[str] = None,
    require_redis: Optional[bool] = None,
) -> DiscoveryFrontier:
    """Create the best available frontier for a discovery session.

    Prefer Redis (or an injectable client) when frontier Redis is enabled so
    discovery state survives API/worker restarts. Durable runs fail loud when
    Redis is required but unavailable (Phase 13.4).
    """
    from core.audit.deep_scan.page_ledger import DurableRedisUnavailable
    from core.jobs.audit_task_config import durable_orchestration_enabled

    must_redis = (
        bool(require_redis)
        if require_redis is not None
        else (bool(durable_orchestration_enabled()) and frontier_redis_enabled())
    )
    if client is not None:
        return RedisDiscoveryFrontier(session_id, client=client)
    if frontier_redis_enabled():
        url = redis_url or _redis_url()
        if not url:
            if must_redis:
                raise DurableRedisUnavailable(
                    f"durable frontier requires REDIS_URL (session={session_id})"
                )
        else:
            try:
                return RedisDiscoveryFrontier(session_id, url)
            except Exception as exc:
                if must_redis:
                    raise DurableRedisUnavailable(
                        f"durable frontier Redis unavailable "
                        f"(session={session_id}): {exc}"
                    ) from exc
                logger.warning(
                    "Redis frontier unavailable (%s); using in-memory frontier", exc
                )
    elif must_redis:
        raise DurableRedisUnavailable(
            f"durable frontier requires Redis (session={session_id})"
        )
    return get_memory_frontier(session_id)

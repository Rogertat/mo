"""Durable per-page ledger for Deep Scan (Phase 4 / E4-S3).

Tracks page work units independently of browser objects. In-memory by default;
Redis-backed when ``AUDIT_DEEP_PAGE_LEDGER_REDIS=1`` (or durable orchestration is
on) and a Redis URL/client is available.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

PAGE_QUEUED = "queued"
PAGE_LEASED = "leased"
PAGE_COMPLETED = "completed"
PAGE_FAILED = "failed"
PAGE_SKIPPED = "skipped"


def _env_flag(name: str) -> Optional[bool]:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return None
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def page_ledger_redis_enabled() -> bool:
    """Explicit flag wins; otherwise follow durable orchestration."""
    explicit = _env_flag("AUDIT_DEEP_PAGE_LEDGER_REDIS")
    if explicit is not None:
        return explicit
    try:
        from core.jobs.audit_task_config import durable_orchestration_enabled

        return bool(durable_orchestration_enabled())
    except Exception:
        return False


@dataclass
class PageLedgerEntry:
    page_id: str
    url: str
    status: str = PAGE_QUEUED
    attempt: int = 0
    lease_token: str = ""
    leased_at: float = 0.0
    reason: str = ""
    updated_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "url": self.url,
            "status": self.status,
            "attempt": self.attempt,
            "lease_token": self.lease_token,
            "leased_at": self.leased_at,
            "reason": self.reason,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PageLedgerEntry":
        return cls(
            page_id=str(data.get("page_id") or ""),
            url=str(data.get("url") or ""),
            status=str(data.get("status") or PAGE_QUEUED),
            attempt=int(data.get("attempt") or 0),
            lease_token=str(data.get("lease_token") or ""),
            leased_at=float(data.get("leased_at") or 0.0),
            reason=str(data.get("reason") or ""),
            updated_at=float(data.get("updated_at") or time.time()),
        )


@dataclass
class PageLedgerSnapshot:
    session_id: str
    pages: List[PageLedgerEntry] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def queued_count(self) -> int:
        return sum(1 for p in self.pages if p.status == PAGE_QUEUED)

    @property
    def leased_count(self) -> int:
        return sum(1 for p in self.pages if p.status == PAGE_LEASED)

    @property
    def completed_count(self) -> int:
        return sum(1 for p in self.pages if p.status == PAGE_COMPLETED)

    @property
    def failed_count(self) -> int:
        return sum(1 for p in self.pages if p.status == PAGE_FAILED)

    def as_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "page_count": len(self.pages),
            "queued": self.queued_count,
            "leased": self.leased_count,
            "completed": self.completed_count,
            "failed": self.failed_count,
            "pages": [p.as_dict() for p in self.pages],
        }


class MemoryPageLedger:
    """Process-local idempotent page ledger."""

    def __init__(self, session_id: str, *, lease_ttl_seconds: int = 180) -> None:
        self.session_id = str(session_id)
        self.lease_ttl_seconds = lease_ttl_seconds
        self._lock = threading.RLock()
        self._by_url: Dict[str, PageLedgerEntry] = {}
        self._by_id: Dict[str, PageLedgerEntry] = {}
        self._order: List[str] = []

    def enqueue_urls(self, urls: Sequence[str]) -> int:
        added = 0
        with self._lock:
            for raw in urls:
                url = str(raw or "").strip()
                if not url or url in self._by_url:
                    continue
                page_id = str(uuid.uuid4())
                entry = PageLedgerEntry(page_id=page_id, url=url)
                self._by_url[url] = entry
                self._by_id[page_id] = entry
                self._order.append(page_id)
                added += 1
        return added

    def lease_next(self, *, worker_id: str = "") -> Optional[PageLedgerEntry]:
        now = time.time()
        with self._lock:
            self._expire_stale_leases_unlocked(now)
            for page_id in self._order:
                entry = self._by_id[page_id]
                if entry.status != PAGE_QUEUED:
                    continue
                entry.status = PAGE_LEASED
                entry.attempt += 1
                entry.lease_token = f"{worker_id or 'w'}:{uuid.uuid4().hex[:12]}"
                entry.leased_at = now
                entry.updated_at = now
                return PageLedgerEntry(**entry.__dict__)
            return None

    def complete(self, page_id: str, *, lease_token: str) -> bool:
        with self._lock:
            entry = self._by_id.get(page_id)
            if entry is None or entry.status != PAGE_LEASED:
                return False
            if entry.lease_token != lease_token:
                return False
            entry.status = PAGE_COMPLETED
            entry.updated_at = time.time()
            entry.lease_token = ""
            return True

    def fail(
        self,
        page_id: str,
        *,
        lease_token: str,
        reason: str = "",
        requeue: bool = False,
    ) -> bool:
        with self._lock:
            entry = self._by_id.get(page_id)
            if entry is None or entry.status != PAGE_LEASED:
                return False
            if entry.lease_token != lease_token:
                return False
            entry.reason = reason or "failed"
            entry.updated_at = time.time()
            entry.lease_token = ""
            if requeue:
                entry.status = PAGE_QUEUED
            else:
                entry.status = PAGE_FAILED
            return True

    def reconcile_stale_leases(self) -> int:
        with self._lock:
            return self._expire_stale_leases_unlocked(time.time())

    def _expire_stale_leases_unlocked(self, now: float) -> int:
        recovered = 0
        for entry in self._by_id.values():
            if entry.status != PAGE_LEASED:
                continue
            if entry.leased_at and (now - entry.leased_at) > self.lease_ttl_seconds:
                entry.status = PAGE_QUEUED
                entry.lease_token = ""
                entry.updated_at = now
                recovered += 1
        return recovered

    def is_drain_complete(self) -> bool:
        snap = self.snapshot()
        return snap.queued_count == 0 and snap.leased_count == 0 and snap.page_count > 0

    def requeue_failed_pages(self) -> List[str]:
        """Move failed pages back to queued for operator retry (Phase 7 / G-073)."""
        requeued: List[str] = []
        with self._lock:
            for entry in self._by_id.values():
                if entry.status != PAGE_FAILED:
                    continue
                entry.status = PAGE_QUEUED
                entry.reason = "operator_retry"
                entry.lease_token = ""
                entry.updated_at = time.time()
                requeued.append(entry.url)
        return requeued

    def snapshot(self) -> PageLedgerSnapshot:
        with self._lock:
            pages = [PageLedgerEntry(**self._by_id[pid].__dict__) for pid in self._order]
            return PageLedgerSnapshot(session_id=self.session_id, pages=pages)


class RedisPageLedger:
    """Redis-backed page ledger (survives worker/API restart)."""

    def __init__(
        self,
        session_id: str,
        *,
        lease_ttl_seconds: int = 180,
        client: Any = None,
        redis_url: str = "",
    ) -> None:
        self.session_id = str(session_id)
        self.lease_ttl_seconds = lease_ttl_seconds
        self._prefix = f"xdr:deep_page_ledger:{self.session_id}"
        if client is not None:
            self._client = client
        else:
            from core.jobs.audit_task_config import make_redis_client

            self._client = make_redis_client(redis_url)
            if self._client is None:
                raise RuntimeError("Redis URL required for RedisPageLedger")
            self._client.ping()

    def _key(self, name: str) -> str:
        return f"{self._prefix}:{name}"

    def _touch(self) -> None:
        for name in ("order", "pages", "by_url"):
            try:
                self._client.expire(self._key(name), 86400)
            except Exception:
                pass

    def _load(self, page_id: str) -> Optional[PageLedgerEntry]:
        raw = self._client.hget(self._key("pages"), page_id)
        if not raw:
            return None
        try:
            return PageLedgerEntry.from_dict(json.loads(raw))
        except Exception:
            return None

    def _save(self, entry: PageLedgerEntry) -> None:
        self._client.hset(self._key("pages"), entry.page_id, json.dumps(entry.as_dict()))
        self._client.hset(self._key("by_url"), entry.url, entry.page_id)
        self._touch()

    def enqueue_urls(self, urls: Sequence[str]) -> int:
        added = 0
        for raw in urls:
            url = str(raw or "").strip()
            if not url:
                continue
            if self._client.hget(self._key("by_url"), url):
                continue
            page_id = str(uuid.uuid4())
            entry = PageLedgerEntry(page_id=page_id, url=url)
            self._client.rpush(self._key("order"), page_id)
            self._save(entry)
            added += 1
        return added

    def lease_next(self, *, worker_id: str = "") -> Optional[PageLedgerEntry]:
        self.reconcile_stale_leases()
        order = list(self._client.lrange(self._key("order"), 0, -1) or [])
        now = time.time()
        for page_id in order:
            entry = self._load(page_id)
            if entry is None or entry.status != PAGE_QUEUED:
                continue
            entry.status = PAGE_LEASED
            entry.attempt += 1
            entry.lease_token = f"{worker_id or 'w'}:{uuid.uuid4().hex[:12]}"
            entry.leased_at = now
            entry.updated_at = now
            self._save(entry)
            return entry
        return None

    def complete(self, page_id: str, *, lease_token: str) -> bool:
        entry = self._load(page_id)
        if entry is None or entry.status != PAGE_LEASED:
            return False
        if entry.lease_token != lease_token:
            return False
        entry.status = PAGE_COMPLETED
        entry.updated_at = time.time()
        entry.lease_token = ""
        self._save(entry)
        return True

    def fail(
        self,
        page_id: str,
        *,
        lease_token: str,
        reason: str = "",
        requeue: bool = False,
    ) -> bool:
        entry = self._load(page_id)
        if entry is None or entry.status != PAGE_LEASED:
            return False
        if entry.lease_token != lease_token:
            return False
        entry.reason = reason or "failed"
        entry.updated_at = time.time()
        entry.lease_token = ""
        entry.status = PAGE_QUEUED if requeue else PAGE_FAILED
        self._save(entry)
        return True

    def reconcile_stale_leases(self) -> int:
        recovered = 0
        now = time.time()
        order = list(self._client.lrange(self._key("order"), 0, -1) or [])
        for page_id in order:
            entry = self._load(page_id)
            if entry is None or entry.status != PAGE_LEASED:
                continue
            if entry.leased_at and (now - entry.leased_at) > self.lease_ttl_seconds:
                entry.status = PAGE_QUEUED
                entry.lease_token = ""
                entry.updated_at = now
                self._save(entry)
                recovered += 1
        return recovered

    def is_drain_complete(self) -> bool:
        snap = self.snapshot()
        return snap.queued_count == 0 and snap.leased_count == 0 and snap.page_count > 0

    def requeue_failed_pages(self) -> List[str]:
        """Move failed pages back to queued for operator retry (Phase 7 / G-073)."""
        requeued: List[str] = []
        order = list(self._client.lrange(self._key("order"), 0, -1) or [])
        for page_id in order:
            entry = self._load(page_id)
            if entry is None or entry.status != PAGE_FAILED:
                continue
            entry.status = PAGE_QUEUED
            entry.reason = "operator_retry"
            entry.lease_token = ""
            entry.updated_at = time.time()
            self._save(entry)
            requeued.append(entry.url)
        return requeued

    def snapshot(self) -> PageLedgerSnapshot:
        order = list(self._client.lrange(self._key("order"), 0, -1) or [])
        pages = []
        for page_id in order:
            entry = self._load(page_id)
            if entry is not None:
                pages.append(entry)
        return PageLedgerSnapshot(session_id=self.session_id, pages=pages)


_LEDGERS: Dict[str, Any] = {}
_LEDGERS_LOCK = threading.Lock()


def _redis_url() -> Optional[str]:
    try:
        from core.jobs.audit_task_config import resolve_optional_redis_url

        return resolve_optional_redis_url()
    except Exception:
        return None


def get_page_ledger(
    session_id: str,
    *,
    lease_ttl_seconds: int = 180,
    client: Any = None,
) -> Any:
    key = str(session_id or "").strip() or "default"
    with _LEDGERS_LOCK:
        ledger = _LEDGERS.get(key)
        if ledger is not None and client is None:
            return ledger
        if client is not None:
            ledger = RedisPageLedger(
                key, lease_ttl_seconds=lease_ttl_seconds, client=client
            )
            _LEDGERS[key] = ledger
            return ledger
        if page_ledger_redis_enabled():
            url = _redis_url()
            if url:
                try:
                    ledger = RedisPageLedger(
                        key, lease_ttl_seconds=lease_ttl_seconds, redis_url=url
                    )
                    _LEDGERS[key] = ledger
                    return ledger
                except Exception as exc:
                    logger.warning(
                        "Redis page ledger unavailable (%s); using in-memory ledger",
                        exc,
                    )
        ledger = MemoryPageLedger(key, lease_ttl_seconds=lease_ttl_seconds)
        _LEDGERS[key] = ledger
        return ledger


def clear_page_ledger(session_id: str) -> None:
    key = str(session_id or "").strip() or "default"
    with _LEDGERS_LOCK:
        _LEDGERS.pop(key, None)
    # Best-effort Redis cleanup so restart/eager tests do not see stale pages.
    try:
        url = _redis_url()
        if not url:
            return
        from core.jobs.audit_task_config import make_redis_client

        client = make_redis_client(url, socket_connect_timeout=1)
        if client is None:
            return
        prefix = f"xdr:deep_page_ledger:{key}"
        for name in ("order", "pages", "by_url"):
            client.delete(f"{prefix}:{name}")
    except Exception:
        pass

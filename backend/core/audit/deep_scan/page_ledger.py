"""Durable per-page ledger for Deep Scan (Phase 4 / E4-S3 foundation).

Tracks page work units independently of browser objects. In-memory by default;
optional Redis when ``AUDIT_DEEP_PAGE_LEDGER_REDIS=1``.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

PAGE_QUEUED = "queued"
PAGE_LEASED = "leased"
PAGE_COMPLETED = "completed"
PAGE_FAILED = "failed"
PAGE_SKIPPED = "skipped"


def page_ledger_redis_enabled() -> bool:
    return os.getenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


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

    def snapshot(self) -> PageLedgerSnapshot:
        with self._lock:
            pages = [PageLedgerEntry(**self._by_id[pid].__dict__) for pid in self._order]
            return PageLedgerSnapshot(session_id=self.session_id, pages=pages)


_LEDGERS: Dict[str, MemoryPageLedger] = {}
_LEDGERS_LOCK = threading.Lock()


def get_page_ledger(session_id: str, *, lease_ttl_seconds: int = 180) -> MemoryPageLedger:
    key = str(session_id or "").strip() or "default"
    with _LEDGERS_LOCK:
        ledger = _LEDGERS.get(key)
        if ledger is None:
            ledger = MemoryPageLedger(key, lease_ttl_seconds=lease_ttl_seconds)
            _LEDGERS[key] = ledger
        return ledger


def clear_page_ledger(session_id: str) -> None:
    key = str(session_id or "").strip() or "default"
    with _LEDGERS_LOCK:
        _LEDGERS.pop(key, None)

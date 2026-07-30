"""Per-domain concurrency gate for durable page tasks (Phase 4 / E4-S4)."""

from __future__ import annotations

import threading
import time
from typing import Dict
from urllib.parse import urlparse

from core.jobs.audit_task_config import load_audit_task_limits


def domain_from_url(url: str) -> str:
    try:
        host = (urlparse(str(url or "")).hostname or "").lower()
        if host.startswith("www."):
            return host[4:]
        return host
    except Exception:
        return ""


class DomainConcurrencyGate:
    """Process-local semaphores keyed by registrable domain."""

    def __init__(self, *, limit: int | None = None) -> None:
        self.limit = max(1, int(limit if limit is not None else load_audit_task_limits().per_domain_concurrency))
        self._lock = threading.Lock()
        self._semaphores: Dict[str, threading.BoundedSemaphore] = {}
        self._holders: Dict[str, int] = {}

    def _sem(self, domain: str) -> threading.BoundedSemaphore:
        with self._lock:
            sem = self._semaphores.get(domain)
            if sem is None:
                sem = threading.BoundedSemaphore(self.limit)
                self._semaphores[domain] = sem
                self._holders[domain] = 0
            return sem

    def acquire(self, url: str, *, timeout_s: float = 30.0) -> bool:
        domain = domain_from_url(url) or "_unknown"
        sem = self._sem(domain)
        deadline = time.time() + max(0.1, float(timeout_s))
        while time.time() < deadline:
            if sem.acquire(blocking=False):
                with self._lock:
                    self._holders[domain] = int(self._holders.get(domain) or 0) + 1
                return True
            time.sleep(0.05)
        return False

    def release(self, url: str) -> None:
        domain = domain_from_url(url) or "_unknown"
        sem = self._sem(domain)
        try:
            sem.release()
        except ValueError:
            return
        with self._lock:
            self._holders[domain] = max(0, int(self._holders.get(domain) or 0) - 1)

    def active_for(self, url: str) -> int:
        domain = domain_from_url(url) or "_unknown"
        with self._lock:
            return int(self._holders.get(domain) or 0)


_GATE: DomainConcurrencyGate | None = None
_GATE_LOCK = threading.Lock()


def get_domain_concurrency_gate() -> DomainConcurrencyGate:
    global _GATE
    with _GATE_LOCK:
        if _GATE is None:
            _GATE = DomainConcurrencyGate()
        return _GATE


def reset_domain_concurrency_gate_for_tests() -> None:
    global _GATE
    with _GATE_LOCK:
        _GATE = None

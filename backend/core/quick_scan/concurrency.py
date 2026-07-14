"""Concurrency limiter for parallel quick scans.

Slots are tracked per ``scan_session_id`` so a user cancel (or project delete)
can free the slot immediately — without waiting for Playwright to finish.
A counter-only design leaked slots when Stop failed to cancel the worker.
"""

from __future__ import annotations

import threading
from typing import Optional, Set

_lock = threading.Lock()
_active_sessions: Set[str] = set()


class ScanConcurrencyLimiter:
    """Thread-safe cap on concurrent Playwright quick scans."""

    def try_acquire(self, session_id: str) -> bool:
        from core.quick_scan.config import QUICK_SCAN_MAX_CONCURRENT

        sid = str(session_id or "").strip()
        if not sid:
            return False
        with _lock:
            if sid in _active_sessions:
                return True
            if len(_active_sessions) >= QUICK_SCAN_MAX_CONCURRENT:
                return False
            _active_sessions.add(sid)
            return True

    def release(self, session_id: Optional[str] = None) -> bool:
        """Release one slot. Prefer ``session_id`` so cancel cannot double-free others.

        Returns True when a slot was actually freed.
        """
        with _lock:
            if session_id is not None:
                sid = str(session_id).strip()
                if sid in _active_sessions:
                    _active_sessions.discard(sid)
                    return True
                return False
            # Legacy no-arg release (tests / emergency): drop one arbitrary slot.
            if not _active_sessions:
                return False
            _active_sessions.pop()
            return True

    def active_count(self) -> int:
        with _lock:
            return len(_active_sessions)

    def reset_for_tests(self) -> None:
        with _lock:
            _active_sessions.clear()


scan_concurrency = ScanConcurrencyLimiter()

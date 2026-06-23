"""Concurrency limiter for parallel quick scans."""

from __future__ import annotations

import threading

_lock = threading.Lock()
_active = 0


class ScanConcurrencyLimiter:
    """Thread-safe cap on concurrent Playwright quick scans."""

    def try_acquire(self) -> bool:
        from services.quick_scan.config import QUICK_SCAN_MAX_CONCURRENT

        global _active
        with _lock:
            if _active >= QUICK_SCAN_MAX_CONCURRENT:
                return False
            _active += 1
            return True

    def release(self) -> None:
        global _active
        with _lock:
            _active = max(0, _active - 1)

    def active_count(self) -> int:
        with _lock:
            return _active


scan_concurrency = ScanConcurrencyLimiter()

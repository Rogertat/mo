"""Tests for quick scan concurrency limiter."""

from __future__ import annotations

from services.quick_scan import config
from services.quick_scan.concurrency import ScanConcurrencyLimiter, scan_concurrency


class TestScanConcurrencyLimiter:
    def test_acquire_release_respects_max(self, monkeypatch):
        monkeypatch.setattr(config, "QUICK_SCAN_MAX_CONCURRENT", 1)
        # Reset module counter via release until zero
        while scan_concurrency.active_count() > 0:
            scan_concurrency.release()

        limiter = ScanConcurrencyLimiter()
        assert limiter.try_acquire() is True
        assert limiter.try_acquire() is False
        limiter.release()
        assert limiter.try_acquire() is True
        limiter.release()

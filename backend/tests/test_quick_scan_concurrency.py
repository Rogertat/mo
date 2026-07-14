"""Tests for quick scan concurrency limiter."""

from __future__ import annotations

from core.quick_scan import config
from core.quick_scan.concurrency import ScanConcurrencyLimiter, scan_concurrency


class TestScanConcurrencyLimiter:
    def test_acquire_release_respects_max(self, monkeypatch):
        monkeypatch.setattr(config, "QUICK_SCAN_MAX_CONCURRENT", 1)
        scan_concurrency.reset_for_tests()

        limiter = ScanConcurrencyLimiter()
        assert limiter.try_acquire("scan_a") is True
        assert limiter.try_acquire("scan_b") is False
        assert limiter.release("scan_a") is True
        assert limiter.try_acquire("scan_b") is True
        assert limiter.release("scan_b") is True

    def test_cancel_releases_specific_session_slot(self, monkeypatch):
        monkeypatch.setattr(config, "QUICK_SCAN_MAX_CONCURRENT", 2)
        scan_concurrency.reset_for_tests()

        assert scan_concurrency.try_acquire("scan_1") is True
        assert scan_concurrency.try_acquire("scan_2") is True
        assert scan_concurrency.try_acquire("scan_3") is False

        # Cancelling scan_1 frees a slot for scan_3 without touching scan_2.
        assert scan_concurrency.release("scan_1") is True
        assert scan_concurrency.try_acquire("scan_3") is True
        assert scan_concurrency.active_count() == 2

        scan_concurrency.reset_for_tests()

    def test_double_release_is_safe(self, monkeypatch):
        monkeypatch.setattr(config, "QUICK_SCAN_MAX_CONCURRENT", 1)
        scan_concurrency.reset_for_tests()

        assert scan_concurrency.try_acquire("scan_x") is True
        assert scan_concurrency.release("scan_x") is True
        assert scan_concurrency.release("scan_x") is False
        assert scan_concurrency.active_count() == 0

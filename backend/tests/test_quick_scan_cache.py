"""Tests for quick scan result cache."""

from __future__ import annotations

from services.quick_scan.cache import QuickScanResultCache


class TestQuickScanResultCache:
    def test_cache_hit_returns_copy(self, monkeypatch):
        monkeypatch.setenv("QUICK_SCAN_CACHE_ENABLED", "true")
        monkeypatch.setenv("QUICK_SCAN_CACHE_TTL_S", "600")
        # Reload config flags used at import — cache reads module-level constants
        from services.quick_scan import config

        monkeypatch.setattr(config, "QUICK_SCAN_CACHE_ENABLED", True)
        monkeypatch.setattr(config, "QUICK_SCAN_CACHE_TTL_S", 600)

        cache = QuickScanResultCache()
        results = {"success": True, "launch_container_detected": True}
        cache.set("example.com", results)

        hit = cache.get("https://example.com")
        assert hit is not None
        assert hit["launch_container_detected"] is True
        hit["launch_container_detected"] = False
        assert results["launch_container_detected"] is True

    def test_cache_miss_when_disabled(self, monkeypatch):
        from services.quick_scan import config

        monkeypatch.setattr(config, "QUICK_SCAN_CACHE_ENABLED", False)
        cache = QuickScanResultCache()
        cache.set("example.com", {"success": True})
        assert cache.get("example.com") is None

"""Tests for quick scan duration stats and route helpers."""

from __future__ import annotations

from services.quick_scan.stats import _percentile
from controllers.quick_scan_controller import _results_to_response


class TestDurationStats:
    def test_percentile_median(self):
        values = [1.0, 2.0, 3.0, 4.0, 10.0]
        assert _percentile(values, 0.50) == 3.0
        assert _percentile(values, 0.95) == 8.8

    def test_percentile_empty(self):
        assert _percentile([], 0.50) is None


class TestResultsResponse:
    def test_results_to_response_includes_gtm_ga_timing(self):
        payload = {
            "success": True,
            "url": "https://example.com",
            "adobe_beacons_detected": False,
            "launch_container_detected": True,
            "rsids_found": [],
            "beacon_count": 0,
            "websdk_detected": False,
            "websdk_edge_requests": [],
            "tealium_detected": False,
            "tealium_requests": [],
            "gtm_detected": True,
            "gtm_requests": ["https://gtm.js"],
            "ga_detected": True,
            "ga_requests": ["https://gtag/js"],
            "scan_duration_seconds": 5.5,
            "scan_duration_formatted": "5.5s",
            "timing_breakdown": {"browser_init_ms": 1000.0, "navigation_ms": 500.0},
            "js_objects": {"hasSatellite": True},
        }
        resp = _results_to_response(payload)
        assert resp.gtm_detected is True
        assert resp.ga_detected is True
        assert resp.timing_breakdown is not None
        assert resp.timing_breakdown.browser_init_ms == 1000.0

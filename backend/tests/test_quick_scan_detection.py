"""Unit tests for Quick Scan detection logic (no Playwright required)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.quick_scan.detection import AnalyticsDetectionState, compile_results
from core.quick_scan.url_utils import format_duration, normalize_url

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "quick_scan"


def _load_fixture(name: str) -> dict:
    with open(FIXTURES_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _simulate_network(state: AnalyticsDetectionState, urls: list[str]) -> None:
    for url in urls:
        state.process_request_url(url, "script")


class TestUrlUtils:
    def test_normalize_adds_https(self):
        assert normalize_url("example.com") == "https://example.com"

    def test_normalize_preserves_https(self):
        assert normalize_url("https://example.com/path") == "https://example.com/path"

    def test_normalize_empty_raises(self):
        with pytest.raises(ValueError):
            normalize_url("")

    def test_format_duration_seconds(self):
        assert format_duration(30.3) == "30.3s"

    def test_format_duration_minutes(self):
        assert format_duration(90) == "1m 30.0s"


class TestBeaconDetection:
    def test_beacon_and_rsid_extraction(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://metrics.example.com/b/ss/examplersid/1/JS-2.23.0/s123456",
            "xhr",
        )
        assert state.has_beacon()
        assert "examplersid" in state.rsids_found
        assert len(state.beacon_urls) == 1

    def test_comma_separated_rsids(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://metrics.example.com/b/ss/rsid1,rsid2/1/JS-2.23.0/s123",
            "xhr",
        )
        assert state.rsids_found == {"rsid1", "rsid2"}


class TestPlatformPatterns:
    def test_launch_script(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://assets.adobedtm.com/launch-abc123.min.js", "script"
        )
        assert len(state.launch_scripts) == 1
        assert state.has_presence_signal()

    def test_dtm_script(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://assets.adobedtm.com/satelliteLib-abc123.min.js", "script"
        )
        assert len(state.dtm_scripts) == 1

    def test_websdk_interact(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://smetrics.example.com/ee/v1/interact?configId=abc", "fetch"
        )
        assert len(state.websdk_edge_requests) == 1

    def test_tealium_utag(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://tags.tiqcdn.com/utag/example/main/prod/utag.js", "script"
        )
        assert state.tealium_seen
        assert len(state.tealium_requests) == 1

    def test_gtm(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://www.googletagmanager.com/gtm.js?id=GTM-ABC", "script"
        )
        assert state.gtm_seen

    def test_ga4(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://www.googletagmanager.com/gtag/js?id=G-ABC123", "script"
        )
        assert state.ga_seen

    @pytest.mark.parametrize("container_id", ["G-ABC123", "AW-935312972", "DC-12345"])
    def test_google_tag_loader_accepts_all_container_types(self, container_id: str):
        state = AnalyticsDetectionState()
        url = f"https://www.googletagmanager.com/gtag/js?id={container_id}"
        state.process_request_url(url, "script")
        assert state.ga_seen
        assert url in state.ga_requests

    def test_google_tag_dom_script_fallback(self):
        state = AnalyticsDetectionState()
        state.process_dom_script_src(
            "https://www.googletagmanager.com/gtag/js?id=AW-935312972"
        )
        assert state.ga_seen


class TestCompositeLogic:
    def test_websdk_requires_launch_and_interact(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://assets.adobedtm.com/launch-abc123.min.js", "script"
        )
        js = {"hasSatellite": True, "hasAlloy": False}
        result = compile_results(state, "https://example.com", js)
        assert result["launch_container_detected"] is True
        assert result["websdk_detected"] is False

    def test_rsid_from_s_account(self):
        state = AnalyticsDetectionState()
        js = {"sAccount": "prodrsid,devrsid"}
        result = compile_results(state, "https://example.com", js)
        assert set(result["rsids_found"]) == {"prodrsid", "devrsid"}

    def test_rsid_beacon_and_s_account_merged(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://metrics.example.com/b/ss/beaconrsid/1/JS/s1", "xhr"
        )
        js = {"sAccount": "jsrsid"}
        result = compile_results(state, "https://example.com", js)
        assert set(result["rsids_found"]) == {"beaconrsid", "jsrsid"}

    def test_rsid_from_launch_data_element(self):
        state = AnalyticsDetectionState()
        js = {"launchRsid": "launch-prod-rsid"}
        result = compile_results(state, "https://example.com", js)
        assert "launch-prod-rsid" in result["rsids_found"]

    def test_websdk_true_with_interact(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://assets.adobedtm.com/launch-abc123.min.js", "script"
        )
        state.process_request_url(
            "https://smetrics.example.com/ee/v1/interact?configId=abc", "fetch"
        )
        js = {"hasSatellite": True, "hasAlloy": False}
        result = compile_results(state, "https://example.com", js)
        assert result["websdk_detected"] is True

    def test_launch_from_satellite_js_only(self):
        state = AnalyticsDetectionState()
        js = {"hasSatellite": True}
        result = compile_results(state, "https://example.com", js)
        assert result["launch_container_detected"] is True

    def test_websdk_detected_from_alloy_global_only(self):
        # window.alloy is a specific Web SDK signal that loads early. AEP must be detected from it
        # even when the late /ee Edge call is missed by the short scan window (the Luma case:
        # alloy present, Edge /ee/interact fires ~8s in, outside the quick-scan budget).
        state = AnalyticsDetectionState()
        js = {"hasSatellite": True, "hasAlloy": True}
        result = compile_results(state, "https://example.com", js)
        assert result["websdk_detected"] is True

    def test_satellite_only_is_not_websdk(self):
        # Guard against false positives: Launch/_satellite alone (no alloy, no Edge call) is NOT
        # AEP — Launch commonly deploys classic Adobe Analytics.
        state = AnalyticsDetectionState()
        js = {"hasSatellite": True, "hasAlloy": False}
        result = compile_results(state, "https://example.com", js)
        assert result["websdk_detected"] is False

    def test_datalayer_alone_is_not_gtm(self):
        # window.dataLayer alone is NOT proof of GTM — any implementation can create it.
        # Only the gtm.js network signal or the google_tag_manager global count.
        state = AnalyticsDetectionState()
        js = {"hasDataLayer": True}
        result = compile_results(state, "https://example.com", js)
        assert result["gtm_detected"] is False

    def test_gtm_from_global_object_only(self):
        state = AnalyticsDetectionState()
        js = {"hasGoogleTagManager": True}
        result = compile_results(state, "https://example.com", js)
        assert result["gtm_detected"] is True

    def test_gtm_from_network_script_only(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://www.googletagmanager.com/gtm.js?id=GTM-ABC", "script"
        )
        result = compile_results(state, "https://example.com", {})
        assert result["gtm_detected"] is True

    def test_google_tag_or_ga4_maps_to_gtm_category(self):
        state = AnalyticsDetectionState()
        state.process_request_url(
            "https://www.googletagmanager.com/gtag/js?id=AW-935312972",
            "script",
        )
        result = compile_results(state, "https://example.com", {})
        assert result["ga_detected"] is True
        assert result["gtm_detected"] is True

    def test_second_pass_catches_missed_beacon(self):
        state = AnalyticsDetectionState()
        state.all_requests.append(
            {
                "url": "https://metrics.example.com/b/ss/latebeacon/1/JS/s1",
                "type": "xhr",
            }
        )
        state.second_pass_all_requests()
        assert state.has_beacon()
        assert "latebeacon" in state.rsids_found


class TestGoldenFixtures:
    @pytest.mark.parametrize(
        "fixture_name",
        [
            "xerabank_launch_gtm.json",
            "websdk_interact_site.json",
            "tealium_utag_site.json",
            "no_analytics_site.json",
        ],
    )
    def test_fixture_flags(self, fixture_name: str):
        fixture = _load_fixture(fixture_name)
        state = AnalyticsDetectionState()
        _simulate_network(state, fixture.get("network_urls", []))
        js = {
            "hasS": False,
            "hasSatellite": False,
            "hasAppMeasurement": False,
            "hasAlloy": False,
            "hasUtag": False,
            "hasDataLayer": False,
            "hasGoogleTagManager": False,
            "hasGtag": False,
        }
        js.update(fixture.get("js_objects", {}))
        result = compile_results(state, fixture["url"], js)

        for key, expected in fixture["expected"].items():
            assert result[key] == expected, f"{fixture_name}: {key} expected {expected}, got {result[key]}"

    def test_xerabank_fixture_js_only_launch(self):
        """xerabank baseline uses JS globals without network URLs in fixture."""
        fixture = _load_fixture("xerabank_launch_gtm.json")
        state = AnalyticsDetectionState()
        js = {
            "hasS": False,
            "hasSatellite": True,
            "hasAppMeasurement": True,
            "hasAlloy": False,
            "hasUtag": False,
            "hasDataLayer": True,
            "hasGoogleTagManager": True,
            "hasGtag": False,
        }
        result = compile_results(state, fixture["url"], js)
        assert result["launch_container_detected"] is True
        assert result["gtm_detected"] is True
        assert result["websdk_detected"] is False

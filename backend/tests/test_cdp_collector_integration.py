"""Unit/integration tests for CDP evidence collector (Phase 2)."""

from __future__ import annotations

import json

import pytest

from core.browser.cdp_collector import CdpEvidenceBundle, CdpEvidenceCollector
from core.browser.cdp_data_layer_collector import (
    CdpDataLayerCollector,
    build_read_data_layers_script,
)
from core.browser.cdp_network_collector import (
    CdpNetworkCollector,
    redact_body,
    redact_sensitive_value,
    redact_url,
)


def test_redact_sensitive_value():
    assert redact_sensitive_value("password", "secret") == "[REDACTED]"
    assert redact_sensitive_value("pageName", "home") == "home"


def test_redact_url_and_body():
    assert "token=%5BREDACTED%5D" in redact_url("https://x.example/b/ss/?token=abc&pe=lnk_o") or "[REDACTED]" in redact_url(
        "https://x.example/b/ss/?token=abc&pe=lnk_o"
    )
    redacted = redact_body("pageName=home&password=hunter2")
    assert "password=%5BREDACTED%5D" in redacted or "[REDACTED]" in redacted
    assert "pageName=home" in redacted


def test_network_collector_records_platform_beacons():
    collector = CdpNetworkCollector(page_id="p1", interaction_id="i1")
    entry = collector.record_request(
        url="https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=Buy",
        method="GET",
        post_data="",
        source="cdp",
    )
    assert entry["platform"] == "launch"
    assert entry["page_id"] == "p1"
    assert entry["interaction_id"] == "i1"
    assert collector.summary()["beacon_count"] == 1

    collector.record_request(
        url="https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=page_view",
        method="POST",
        post_data="",
    )
    collector.record_request(
        url="https://edge.adobedc.net/ee/v1/collect",
        method="POST",
        post_data='{"events":[{"xdm":{"eventType":"web.webpagedetails.pageViews"}}]}',
    )
    summary = collector.summary()
    assert summary["beacon_count"] == 3
    assert "launch" in summary["by_platform"]
    assert "gtm" in summary["by_platform"]
    assert "aep_websdk" in summary["by_platform"]


def test_build_read_data_layers_script_includes_namespaces():
    script = build_read_data_layers_script(["dataLayer", "adobeDataLayer"])
    assert "dataLayer" in script
    assert "adobeDataLayer" in script


@pytest.mark.asyncio
async def test_data_layer_collector_reads_tab():
    class _Tab:
        async def evaluate(self, script):
            assert "dataLayer" in script
            return json.dumps(
                {
                    "dataLayer": {"present": True, "value": [{"event": "page_view"}]},
                    "adobeDataLayer": {"present": False, "value": None},
                }
            )

    collector = CdpDataLayerCollector(page_id="p1", namespaces=["dataLayer", "adobeDataLayer"])
    snap = await collector.read(_Tab())
    assert snap["layers"]["dataLayer"]["present"] is True
    assert collector.summary()["present_namespaces"] == ["dataLayer"]


@pytest.mark.asyncio
async def test_evidence_collector_drain_uses_network_and_layers(monkeypatch):
    class _Tab:
        async def evaluate(self, script):
            if "cdpCollectorBeaconCapture" in script or "cdpAuditBeaconCapture" in script:
                return json.dumps(
                    [
                        {
                            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o",
                            "body": "",
                            "source": "sendBeacon",
                        }
                    ]
                )
            return json.dumps({"dataLayer": {"present": True, "value": []}})

    collector = CdpEvidenceCollector(page_id="https://example.com/", scan_type="page_scan")

    async def _noop_attach(_tab):
        return None

    async def _noop_hooks(_tab):
        return None

    monkeypatch.setattr(collector.network, "attach", _noop_attach)
    monkeypatch.setattr(collector.network, "install_hooks", _noop_hooks)

    await collector.attach(_Tab())
    bundle = await collector.drain(_Tab())
    assert isinstance(bundle, CdpEvidenceBundle)
    assert bundle.beacon_count == 1 or bundle.request_count >= 1
    assert "dataLayer" in bundle.data_layers
    assert collector.summary()["network"]["request_count"] >= 1

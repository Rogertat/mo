"""Unit tests for AEP Web SDK Tag Scan parser."""

from __future__ import annotations

from pathlib import Path

from core.audit.tag_scan.adobe_parser import parse_launch_build
from core.audit.tag_scan.aep_parser import parse_aep_deployment
from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
)

LAUNCH_FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "tag_scan"
    / "launch-AEPDEMO123456-production.min.js"
)
ALLOY_FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "tag_scan" / "alloy-2.19.0.min.js"
)
LAUNCH_URL = "https://assets.adobedtm.com/launch-AEPDEMO123456-production.min.js"
ALLOY_URL = "https://cdn1.adoberesources.net/alloy/2.19.0/alloy.min.js"

RUNTIME_ONLY_SNIPPET = """
(function(){
  fetch("https://edge.adobedc.net/ee/v1/interact?configId=abc");
})();
"""


class TestAepParserLaunchHosted:
    def test_reuses_launch_parse_for_alloy_rules(self):
        launch_body = LAUNCH_FIXTURE.read_text(encoding="utf-8")
        launch_parse = parse_launch_build(launch_body, artifact_url=LAUNCH_URL)
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch", "aep_launch_hosted"],
            signals={
                "datastream_id": "11111111-2222-3333-4444-555555555555",
                "satellite_marker": True,
            },
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url=LAUNCH_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="aep_launch_hosted",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://example.com",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                    metadata={"datastream_id": "11111111-2222-3333-4444-555555555555"},
                ),
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=LAUNCH_URL,
                    status="fetched",
                    platform="adobe_launch",
                    body=launch_body,
                )
            ]
        )

        result = parse_aep_deployment(
            discovery=discovery,
            fetch_result=fetch_result,
            launch_parse=launch_parse,
        )

        assert result.deployment_pattern == "launch_hosted"
        assert result.launch_reused is True
        assert result.datastream_id == "11111111-2222-3333-4444-555555555555"
        assert len(result.event_markers) >= 2
        page_marker = next(
            marker
            for marker in result.event_markers
            if marker.xdm_event_type == "web.webPageDetails.pageViews"
        )
        assert page_marker.source == "launch_rule"
        assert page_marker.disposition == "discovered"
        assert page_marker.datalayer_event_name == "pageLoad"

        click_marker = next(
            marker
            for marker in result.event_markers
            if marker.marker_id == "RL-aep-click"
        )
        assert click_marker.event_type == "click"
        assert click_marker.datalayer_event_name == ""
        assert any(
            signal.signal_type == "alloy_extension_present" for signal in result.config_signals
        )

    def test_opaque_launch_alloy_rule_is_ambiguous(self):
        launch_body = LAUNCH_FIXTURE.read_text(encoding="utf-8")
        launch_parse = parse_launch_build(launch_body, artifact_url=LAUNCH_URL)
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_launch_hosted"],
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_launch_hosted",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://example.com",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch_result = FetchResult(artifacts=[])

        result = parse_aep_deployment(
            discovery=discovery,
            fetch_result=fetch_result,
            launch_parse=launch_parse,
        )

        opaque = next(
            marker for marker in result.event_markers if marker.marker_id == "RL-aep-opaque"
        )
        assert opaque.disposition == "ambiguous"
        assert opaque.has_custom_code is True


class TestAepParserStandaloneAlloy:
    def test_recovers_configure_and_sendevent_markers(self):
        alloy_body = ALLOY_FIXTURE.read_text(encoding="utf-8")
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_standalone"],
            signals={
                "datastream_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                "org_id": "65B229AE5ED637A00A495E96@AdobeOrg",
                "alloy_global_marker": True,
            },
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=ALLOY_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=ALLOY_URL,
                    status="fetched",
                    platform="aep_standalone",
                    body=alloy_body,
                )
            ]
        )

        result = parse_aep_deployment(discovery=discovery, fetch_result=fetch_result)

        assert result.deployment_pattern == "standalone"
        assert result.datastream_id == "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
        assert result.org_id == "65B229AE5ED637A00A495E96@AdobeOrg"
        assert result.edge_domain == "edge.adobedc.net"
        xdm_types = {marker.xdm_event_type for marker in result.event_markers}
        assert "web.webPageDetails.pageViews" in xdm_types
        assert "web.webinteraction.linkClicks" in xdm_types

    def test_opaque_sendevent_is_ambiguous(self):
        alloy_body = ALLOY_FIXTURE.read_text(encoding="utf-8")
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_standalone"],
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=ALLOY_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=ALLOY_URL,
                    status="fetched",
                    platform="aep_standalone",
                    body=alloy_body,
                )
            ]
        )

        result = parse_aep_deployment(discovery=discovery, fetch_result=fetch_result)

        assert any(
            marker.marker_id.startswith("alloy_sendevent_opaque")
            for marker in result.event_markers
        )
        assert "opaque_sendevent_without_xdm_event_type" in result.warnings

    def test_runtime_only_reference_is_ambiguous_not_proof(self):
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_standalone"],
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=ALLOY_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=ALLOY_URL,
                    status="fetched",
                    platform="aep_standalone",
                    body=RUNTIME_ONLY_SNIPPET,
                )
            ]
        )

        result = parse_aep_deployment(discovery=discovery, fetch_result=fetch_result)

        assert any(
            signal.disposition == "ambiguous"
            and signal.signal_type == "runtime_endpoint_reference"
            for signal in result.config_signals
        )
        joined = " ".join(result.limitations).lower()
        assert "does not prove" in joined


class TestAepParserHybrid:
    def test_merges_launch_and_alloy_evidence(self):
        launch_body = LAUNCH_FIXTURE.read_text(encoding="utf-8")
        alloy_body = ALLOY_FIXTURE.read_text(encoding="utf-8")
        launch_parse = parse_launch_build(launch_body, artifact_url=LAUNCH_URL)
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch", "aep_standalone", "aep_launch_hosted"],
            signals={"alloy_global_marker": True},
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url=LAUNCH_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="hybrid",
                    artifact_url=ALLOY_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="aep_launch_hosted",
                    deployment_pattern="hybrid",
                    artifact_url="https://example.com",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=LAUNCH_URL,
                    status="fetched",
                    platform="adobe_launch",
                    body=launch_body,
                ),
                FetchedArtifact(
                    url=ALLOY_URL,
                    status="fetched",
                    platform="aep_standalone",
                    body=alloy_body,
                ),
            ]
        )

        result = parse_aep_deployment(
            discovery=discovery,
            fetch_result=fetch_result,
            launch_parse=launch_parse,
        )

        assert result.deployment_pattern == "hybrid"
        assert result.launch_reused is True
        assert result.datastream_id == "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
        sources = {marker.source for marker in result.event_markers}
        assert "launch_rule" in sources
        assert "alloy_script" in sources or "hybrid_merge" in sources

    def test_limitations_state_configuration_only(self):
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_standalone"],
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_standalone",
                    deployment_pattern="standalone",
                    artifact_url=ALLOY_URL,
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch_result = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=ALLOY_URL,
                    status="fetched",
                    platform="aep_standalone",
                    body=ALLOY_FIXTURE.read_text(encoding="utf-8"),
                )
            ]
        )

        result = parse_aep_deployment(discovery=discovery, fetch_result=fetch_result)
        joined = " ".join(result.limitations).lower()
        assert "configuration assessment" in joined
        assert "does not prove" in joined

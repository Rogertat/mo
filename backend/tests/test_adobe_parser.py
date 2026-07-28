"""Unit tests for Adobe Launch Tag Scan parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.audit.tag_scan.adobe_parser import parse_launch_build

FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "tag_scan" / "launch-ENDEMO123456-development.min.js"
)

MODERN_SNIPPET = r"""
window._satellite={buildInfo:{buildDate:"2026-07-27T17:12:07Z",turbineVersion:"29.1.0",minified:!0}};
var dataElements={"01|Global|PageName":{modulePath:"gcoe-adobe-client-data-layer/src/lib/dataElements/datalayerComputedState.js",settings:{path:"pageInfo.name"}},"Page Info - Title":{modulePath:"core/src/lib/dataElements/pageInfo.js",settings:{attribute:"title"}}};
var extensions={core:{displayName:"Core"},"adobe-analytics":{displayName:"Adobe Analytics"}};
var rules=[{id:"RL-page",name:"Page View Rule Using API",events:[{modulePath:"gcoe-adobe-client-data-layer/src/lib/events/datalayerPushListener.js",settings:{scope:"all",method:"specificEvent",eventKey:"pageLoad"},ruleOrder:50}],conditions:[],actions:[{modulePath:"adobe-analytics/src/lib/actions/sendBeacon.js",settings:{type:"page"},timeout:2e3}]}];
"""


class TestAdobeLaunchParser:
    def test_fixture_recovers_rules_and_data_elements(self):
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_launch_build(body, artifact_url="file://fixture")
        assert len(result.rule_details) >= 4
        assert len(result.data_element_details) >= 3
        assert result.property_metadata is not None
        assert result.property_metadata.property_name == "Xerago - Web Property Demo"
        assert "xerabank.example.com" in result.property_metadata.domains
        assert result.parse_status in {"complete", "partial"}

    def test_modern_turbine_snippet(self):
        result = parse_launch_build(MODERN_SNIPPET)
        assert len(result.rule_details) >= 1
        rule_names = {rule.name for rule in result.rule_details}
        assert "Page View Rule Using API" in rule_names
        event_keys = {
            event.settings_summary.get("eventKey")
            for rule in result.rule_details
            for event in rule.events
        }
        assert "pageLoad" in event_keys

    def test_empty_body_is_failed(self):
        result = parse_launch_build("")
        assert result.parse_status == "failed"
        assert "empty_launch_build_body" in result.warnings

    def test_limitations_state_configuration_only(self):
        result = parse_launch_build(MODERN_SNIPPET)
        joined = " ".join(result.limitations).lower()
        assert "configuration assessment" in joined
        assert "runtime" in joined

    def test_send_beacon_actions_flagged(self):
        result = parse_launch_build(MODERN_SNIPPET)
        beacons = [
            action.is_send_beacon
            for rule in result.rule_details
            for action in rule.actions
        ]
        assert any(beacons)

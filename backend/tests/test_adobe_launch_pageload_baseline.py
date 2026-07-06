"""Tests for Adobe Launch pageload baseline detection."""

from services.adobe_launch_pageload_baseline import (
    components_include_page_send_beacon,
    resolve_skip_global_rule_from_property_rules,
    rule_name_indicates_global_pageload,
)


def _send_beacon_component(beacon_type: str) -> dict:
    return {
        "attributes": {
            "delegate_descriptor_id": "adobe-analytics::actions::send-beacon",
            "name": "send-beacon",
            "settings": {"type": beacon_type},
        }
    }


def test_rule_name_indicates_global_pageload():
    assert rule_name_indicates_global_pageload("Global Page Load") is True
    assert rule_name_indicates_global_pageload("Page View Rule Using API") is True
    assert rule_name_indicates_global_pageload("01|Global|Page View") is False
    assert rule_name_indicates_global_pageload("CTA Click Rule") is False


def test_components_include_page_send_beacon():
    assert components_include_page_send_beacon([_send_beacon_component("page")]) is True
    assert components_include_page_send_beacon([_send_beacon_component("link")]) is False


def test_resolve_skip_global_from_named_global_rule():
    rules = [{"id": "RL1", "attributes": {"name": "Page View Rule Using API"}}]
    assert resolve_skip_global_rule_from_property_rules(rules, {}) is True


def test_resolve_skip_global_from_custom_rule_with_page_beacon():
    rules = [{"id": "RL2", "attributes": {"name": "01|Site health|Page View"}}]
    components = [_send_beacon_component("page")]
    assert resolve_skip_global_rule_from_property_rules(rules, {"RL2": components}) is True


def test_resolve_skip_global_false_for_append_only_pageload():
    rules = [{"id": "RL3", "attributes": {"name": "Pageload Metric Rule"}}]
    components = [
        {
            "attributes": {
                "delegate_descriptor_id": "common-analytics-plugins::actions::initialize-apl",
                "name": "append-to-list",
                "settings": {},
            }
        }
    ]
    assert resolve_skip_global_rule_from_property_rules(rules, {"RL3": components}) is False


def test_resolve_skip_global_false_for_empty_property():
    assert resolve_skip_global_rule_from_property_rules([], {}) is False

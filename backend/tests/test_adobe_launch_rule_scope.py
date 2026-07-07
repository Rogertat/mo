"""Tests for scoped Adobe Launch heal rule components."""

from services.adobe_launch_rule_components import (
    build_rule_component_payloads,
    components_from_rule_payloads,
)


def test_build_rule_component_payloads_includes_heal_condition():
    rule = {
        "name": "01|Global|Click|Adobe Analytics|Click to Phone",
        "metric_name": "Click to Phone",
        "event_datalayer_name": "internalcampaignClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "Click to Phone", "linkType": "lnk_o"},
        "condition_source": "return true;",
        "associated_evars": [],
    }
    extension_ids = {
        "client-data-layer": "EXcdl",
        "adobe-analytics": "EXaa",
        "core": "EXcore",
    }
    payloads = build_rule_component_payloads(
        rule,
        "RL1",
        extension_ids,
        {},
    )
    rows = components_from_rule_payloads(payloads)
    delegates = [row["delegate_descriptor_id"] for row in rows]
    assert "core::conditions::custom-code" in delegates
    condition = next(row for row in rows if row["delegate_descriptor_id"] == "core::conditions::custom-code")
    assert condition["settings"]["source"] == "return true;"

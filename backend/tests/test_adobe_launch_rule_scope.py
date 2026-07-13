"""Tests for scoped Adobe Launch heal rule components."""

from core.platform.launch.rule_components import (
    build_rule_component_payloads,
    components_from_rule_payloads,
    validate_rule_components_from_payloads,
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


def test_build_rule_component_payloads_heal_click_trigger_pushes_datalayer_on_click():
    rule = {
        "name": "01|Global|Click|Adobe Analytics|Click to Phone",
        "trigger_type": "click",
        "metric_name": "Click to Phone",
        "event_datalayer_name": "internalcampaignClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "Click to Phone", "linkType": "o"},
        "element_selector": 'a[href^="tel:"]',
        "heal_datalayer_push_source": (
            "window.adobeDataLayer = window.adobeDataLayer || [];\n"
            "window.adobeDataLayer.push({event: 'internalcampaignClick'});"
        ),
        "kpi_name": "Click to Phone",
        "associated_evars": [
            {"name": "eVar1", "kpi_name": "Click to Phone", "dimension_name": "CTA Text"},
            {"name": "eVar2", "kpi_name": "Click to Phone", "dimension_name": "Category"},
        ],
    }
    extension_ids = {
        "client-data-layer": "EXcdl",
        "adobe-analytics": "EXaa",
        "core": "EXcore",
    }
    de_map = {
        "Click to Phone|eVar1": "01|Global|CTAText",
        "Click to Phone|eVar2": "02|Global|Category",
    }
    payloads = build_rule_component_payloads(rule, "RL1", extension_ids, de_map)
    rows = components_from_rule_payloads(payloads)
    delegates = [row["delegate_descriptor_id"] for row in rows]
    assert "gcoe-adobe-client-data-layer::events::datalayer-push" not in delegates
    assert "core::events::click" in delegates
    assert "core::actions::custom-code" in delegates
    set_vars = next(row for row in rows if row["delegate_descriptor_id"] == "adobe-analytics::actions::set-variables")
    evars = set_vars["settings"]["trackerProperties"]["eVars"]
    assert evars[0]["value"] == "%01|Global|CTAText%"
    assert evars[1]["value"] == "%02|Global|Category%"
    # condition_source is ignored for click-trigger heals; validation must match builder.
    rule_with_condition = {**rule, "condition_source": "return true;"}
    payloads_with_condition = build_rule_component_payloads(
        rule_with_condition, "RL1", extension_ids, de_map
    )
    assert validate_rule_components_from_payloads(
        payloads_with_condition, rule_with_condition
    ) is None

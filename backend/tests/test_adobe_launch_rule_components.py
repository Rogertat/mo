import json

import pytest

from services.adobe_launch_rule_components import (
    DELEGATE_CLEAR_VARIABLES,
    DELEGATE_DATALAYER_PUSH,
    DELEGATE_SEND_BEACON,
    DELEGATE_SET_VARIABLES,
    build_rule_component_payloads,
    build_send_beacon_settings,
    build_set_variables_tracker_properties,
    interaction_rule_requires_send_beacon,
    is_pageload_trigger,
    summarize_heal_send_beacon_plan,
    validate_rule_components_have_send_beacon,
    validate_rules_send_beacon_readiness,
)


def _interaction_rule() -> dict:
    return {
        "name": "01|Global|Click|Adobe Analytics|CTA Click",
        "trigger_type": "click",
        "metric_name": "CTA Click",
        "event_name": "event5",
        "event_id": "event5",
        "event_datalayer_name": "ctaClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "CTA Click", "linkType": "o"},
        "associated_evars": [
            {"name": "eVar10", "dimension_name": "Button", "data_layer_path": ["cta", "label"]}
        ],
    }


def test_is_pageload_trigger_normalizes_labels():
    assert is_pageload_trigger("Page Load") is True
    assert is_pageload_trigger("click") is False


def test_interaction_rule_requires_send_beacon():
    assert interaction_rule_requires_send_beacon(_interaction_rule()) is True
    assert interaction_rule_requires_send_beacon({"trigger_type": "pageload"}) is False


def test_build_set_variables_omits_missing_data_elements_without_fallback():
    rule = _interaction_rule()
    tracker = build_set_variables_tracker_properties(rule, {})
    assert "eVars" not in tracker
    assert tracker["events"] == [{"name": "event5: CTA Click"}]


def test_build_set_variables_maps_resolved_data_elements():
    rule = _interaction_rule()
    tracker = build_set_variables_tracker_properties(
        rule,
        {"eVar10": "03|Global|ButtonLabel"},
    )
    assert tracker["eVars"] == [
        {"name": "eVar10", "type": "value", "value": "%03|Global|ButtonLabel%"}
    ]


def test_build_send_beacon_settings_for_link_rule():
    settings = build_send_beacon_settings(_interaction_rule())
    assert settings == {
        "type": "link",
        "linkName": "CTA Click",
        "linkType": "o",
    }


def test_build_rule_component_payloads_includes_send_beacon_for_interaction_rule():
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    payloads = build_rule_component_payloads(
        _interaction_rule(),
        "RL123",
        extension_ids,
        {"eVar10": "03|Global|ButtonLabel"},
    )
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert delegate_ids == [
        DELEGATE_DATALAYER_PUSH,
        DELEGATE_SET_VARIABLES,
        DELEGATE_SEND_BEACON,
        DELEGATE_CLEAR_VARIABLES,
    ]
    send_beacon_payload = payloads[2]["data"]["attributes"]
    assert send_beacon_payload["order"] == 1
    assert json.loads(send_beacon_payload["settings"]) == {
        "type": "link",
        "linkName": "CTA Click",
        "linkType": "o",
    }


def test_build_rule_component_payloads_pageload_uses_append_to_list_not_send_beacon():
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    rule = {
        **_interaction_rule(),
        "trigger_type": "pageload",
        "beacon_type": "page",
        "link_settings": {},
    }
    payloads = build_rule_component_payloads(rule, "RL123", extension_ids, {})
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert DELEGATE_SEND_BEACON not in delegate_ids
    assert len(payloads) == 3


def test_validate_rules_send_beacon_readiness_requires_event_id():
    rule = _interaction_rule()
    rule.pop("event_id")
    message = validate_rules_send_beacon_readiness([rule])
    assert message is not None
    assert "event_id" in message


def test_validate_rule_components_have_send_beacon_accepts_complete_chain():
    rule = _interaction_rule()
    components = [
        {"attributes": {"delegate_descriptor_id": DELEGATE_DATALAYER_PUSH}},
        {"attributes": {"delegate_descriptor_id": DELEGATE_SET_VARIABLES}},
        {
            "attributes": {
                "delegate_descriptor_id": DELEGATE_SEND_BEACON,
                "settings": json.dumps(build_send_beacon_settings(rule)),
            }
        },
        {"attributes": {"delegate_descriptor_id": DELEGATE_CLEAR_VARIABLES}},
    ]
    assert validate_rule_components_have_send_beacon(components, rule) is None


def test_validate_rule_components_have_send_beacon_rejects_missing_send_beacon():
    rule = _interaction_rule()
    components = [
        {"attributes": {"delegate_descriptor_id": DELEGATE_DATALAYER_PUSH}},
        {"attributes": {"delegate_descriptor_id": DELEGATE_SET_VARIABLES}},
    ]
    message = validate_rule_components_have_send_beacon(components, rule)
    assert message is not None
    assert "Send Beacon" in message


def test_summarize_heal_send_beacon_plan():
    summary = summarize_heal_send_beacon_plan(
        [
            _interaction_rule(),
            {"trigger_type": "pageload", "name": "page rule"},
        ]
    )
    assert summary == {
        "total_rules": 2,
        "interaction_rules": 1,
        "pageload_rules": 1,
        "send_beacon_actions_planned": 1,
    }

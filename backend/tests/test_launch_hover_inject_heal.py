"""Hover Auto Heal must stamp inject push source (not fail on approved push source)."""

from __future__ import annotations

from core.contract.goal_generator import contract_from_dict
from core.heal.launch.core.launch_rule_scope import (
    build_heal_hover_push_source,
    stamp_heal_rule_scope_on_metric,
)
from core.platform.launch.rule_components import (
    DELEGATE_CORE_HOVER,
    build_rule_component_payloads,
    components_from_rule_payloads,
    heal_uses_hover_inject_trigger,
    validate_trigger_mode_intent,
)


def _hover_contract():
    contract = contract_from_dict(
        {
            "interaction_filter_key": "hover_tooltip",
            "platform": "adobe_launch",
            "datalayer_event_name": "hoverTooltip",
            "datalayer_root": "hover",
            "event_trigger_type": "mouseover",
            "beacon_type": "link",
            "required_field_paths": ["hover.element"],
            "expected_datalayer_push": {
                "event": "hoverTooltip",
                "hover": {"element": "Help"},
            },
            "provenance": {
                "contract_source": "approved_injected",
                "publish_authorized": True,
                "data_layer_namespace": "adobeDataLayer",
            },
        }
    )
    assert contract is not None
    return contract


def test_hover_inject_stamps_push_source():
    row = {
        "gap_code": "missing_tracking",
        "interaction_filter_key": "hover_tooltip",
        "data_layer_namespace": "adobeDataLayer",
        "event_name_approved": True,
        "duplicate_risk_preflight": {"passed": True},
        "element_context": {
            "selector": "[data-tooltip]",
            "selector_unique": True,
            "selector_source": "family",
        },
    }
    element = {
        "selector": "[data-tooltip]",
        "selector_unique": True,
        "selector_source": "family",
    }
    metric = stamp_heal_rule_scope_on_metric(
        {"metadata": {}},
        _hover_contract(),
        element,
        row,
    )
    meta = metric["metadata"]
    assert meta["trigger_mode"] == "inject"
    assert meta.get("element_selector")
    push = meta.get("heal_datalayer_push_source") or ""
    assert push, "hover inject must stamp approved push source"
    assert "hover" in push
    assert "element" in push
    assert "adobeDataLayer" in push or ".push(" in push


def test_build_heal_hover_push_source_requires_event():
    contract = _hover_contract()
    assert build_heal_hover_push_source(contract)
    contract.datalayer_event_name = ""
    assert build_heal_hover_push_source(contract) == ""


def test_hover_rule_uses_core_hover_and_passes_validation():
    push = build_heal_hover_push_source(_hover_contract())
    rule = {
        "name": "01|Global|Hover|Adobe Analytics|Hover Tooltip [4bcf5e]",
        "trigger_mode": "inject",
        "trigger_type": "mouseover",
        "interaction_filter_key": "hover_tooltip",
        "element_selector": "[data-tooltip]",
        "heal_datalayer_push_source": push,
        "event_datalayer_name": "hoverTooltip",
        "metric_name": "Hover Tooltip",
        "beacon_type": "link",
        "link_settings": {"linkName": "Hover Tooltip", "linkType": "o"},
        "associated_evars": [],
    }
    assert heal_uses_hover_inject_trigger(rule) is True
    assert validate_trigger_mode_intent(rule) is None

    payloads = build_rule_component_payloads(
        rule,
        "RL_HOVER",
        {
            "core": "EXT_CORE",
            "adobe-analytics": "EXT_AA",
            "client-data-layer": "EXT_ACDL",
        },
        {},
    )
    delegates = [
        row.get("delegate_descriptor_id")
        for row in components_from_rule_payloads(payloads)
    ]
    assert DELEGATE_CORE_HOVER in delegates
    assert "core::events::click" not in delegates


def test_hover_inject_without_push_source_still_rejected():
    rule = {
        "name": "01|Global|Click|Adobe Analytics|Hover Tooltip [4bcf5e]",
        "trigger_mode": "inject",
        "trigger_type": "mouseover",
        "interaction_filter_key": "hover_tooltip",
        "element_selector": "[data-tooltip]",
    }
    err = validate_trigger_mode_intent(rule)
    assert err and "approved push source" in err

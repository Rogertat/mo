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


def test_listen_clickinteraction_synthesizes_phone_scope_condition():
    """Unscoped clickInteraction listeners false-pass every CTA; synthesize a gate."""
    rule = {
        "name": "03|Global|Click|Adobe Analytics|Click to Phone",
        "metric_name": "Click to Phone",
        "event_datalayer_name": "clickInteraction",
        "beacon_type": "link",
        "link_settings": {"linkName": "Click to Phone", "linkType": "o"},
        "trigger_mode": "listen",
        "interaction_filter_key": "click_phone",
        "associated_evars": [],
    }
    extension_ids = {
        "client-data-layer": "EXcdl",
        "adobe-analytics": "EXaa",
        "core": "EXcore",
    }
    payloads = build_rule_component_payloads(rule, "RL1", extension_ids, {})
    rows = components_from_rule_payloads(payloads)
    condition = next(
        row
        for row in rows
        if row["delegate_descriptor_id"] == "core::conditions::custom-code"
    )
    source = condition["settings"]["source"].lower()
    assert "click to phone" in source or "tel:" in source
    assert validate_rule_components_from_payloads(payloads, rule) is None


def test_listen_shared_event_without_scope_or_filter_is_rejected():
    from core.platform.launch.rule_components import validate_trigger_mode_intent

    error = validate_trigger_mode_intent(
        {
            "name": "Unscoped clickInteraction",
            "trigger_mode": "listen",
            "event_datalayer_name": "clickInteraction",
        }
    )
    assert error is not None
    assert "Heal scope condition" in error

def test_build_rule_component_payloads_heal_click_trigger_pushes_datalayer_on_click():
    rule = {
        "name": "01|Global|Click|Adobe Analytics|Click to Phone",
        "trigger_type": "click",
        "metric_name": "Click to Phone",
        "event_datalayer_name": "internalcampaignClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "Click to Phone", "linkType": "o"},
        "trigger_mode": "inject",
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


def test_component_builder_rejects_implicit_injection_without_mode():
    rule = {
        "name": "Implicit unsafe heal",
        "trigger_type": "click",
        "metric_name": "CTA Click",
        "event_datalayer_name": "ctaClick",
        "beacon_type": "link",
        "element_selector": "#buy",
        "heal_datalayer_push_source": "window.adobeDataLayer.push({event: 'ctaClick'});",
    }
    try:
        build_rule_component_payloads(
            rule,
            "RL1",
            {
                "client-data-layer": "EXcdl",
                "adobe-analytics": "EXaa",
                "core": "EXcore",
            },
            {},
        )
    except ValueError as exc:
        assert "missing trigger_mode" in str(exc)
    else:
        raise AssertionError("implicit injection must be rejected")


def test_component_builder_rejects_listen_mode_with_push_source():
    rule = {
        "name": "Contradictory heal",
        "trigger_type": "click",
        "metric_name": "CTA Click",
        "event_datalayer_name": "ctaClick",
        "beacon_type": "link",
        "trigger_mode": "listen",
        "heal_datalayer_push_source": "window.adobeDataLayer.push({event: 'ctaClick'});",
    }
    try:
        build_rule_component_payloads(
            rule,
            "RL1",
            {
                "client-data-layer": "EXcdl",
                "adobe-analytics": "EXaa",
                "core": "EXcore",
            },
            {},
        )
    except ValueError as exc:
        assert "listen mode" in str(exc)
    else:
        raise AssertionError("contradictory listen intent must be rejected")


def test_build_rule_component_payloads_scroll_inject_uses_custom_code_event():
    from core.platform.launch.rule_components import (
        build_rule_component_payloads,
        components_from_rule_payloads,
        validate_rule_components_from_payloads,
        validate_trigger_mode_intent,
    )

    rule = {
        "name": "01|Global|Scroll|Adobe Analytics|Scroll Depth",
        "trigger_type": "scroll",
        "metric_name": "Scroll Depth",
        "event_datalayer_name": "scrollDepth",
        "beacon_type": "link",
        "link_settings": {"linkName": "Scroll Depth", "linkType": "o"},
        "trigger_mode": "inject",
        "interaction_filter_key": "scroll",
        "heal_datalayer_push_source": (
            "var payload = { event: 'scrollDepth', scroll: { percent: '25%' } };\n"
            "window.adobeDataLayer = window.adobeDataLayer || [];\n"
            "window.adobeDataLayer.push(payload);"
        ),
        "kpi_name": "Scroll Depth",
        "associated_evars": [
            {
                "name": "eVar10",
                "kpi_name": "Scroll Depth",
                "dimension_name": "Scroll Percent",
            },
        ],
    }
    assert validate_trigger_mode_intent(rule) is None

    extension_ids = {
        "client-data-layer": "EXcdl",
        "adobe-analytics": "EXaa",
        "core": "EXcore",
    }
    payloads = build_rule_component_payloads(rule, "RL1", extension_ids, {})
    rows = components_from_rule_payloads(payloads)
    delegates = [row["delegate_descriptor_id"] for row in rows]
    assert "core::events::click" not in delegates
    assert "gcoe-adobe-client-data-layer::events::datalayer-push" not in delegates
    assert "core::events::custom-code" in delegates
    assert "core::actions::custom-code" in delegates
    event = next(
        row for row in rows if row["delegate_descriptor_id"] == "core::events::custom-code"
    )
    assert "milestones" in event["settings"]["source"]
    assert validate_rule_components_from_payloads(payloads, rule) is None


def test_validate_scroll_inject_without_element_selector_ok():
    from core.platform.launch.rule_components import validate_trigger_mode_intent

    error = validate_trigger_mode_intent(
        {
            "name": "01|Global|Scroll|Adobe Analytics|Scroll Depth",
            "trigger_type": "scroll",
            "trigger_mode": "inject",
            "interaction_filter_key": "scroll",
            "heal_datalayer_push_source": "window.adobeDataLayer.push({event:'scrollDepth'});",
        }
    )
    assert error is None

    still_requires_push = validate_trigger_mode_intent(
        {
            "name": "01|Global|Scroll|Adobe Analytics|Scroll Depth",
            "trigger_type": "scroll",
            "trigger_mode": "inject",
            "interaction_filter_key": "scroll",
        }
    )
    assert still_requires_push is not None
    assert "push source" in still_requires_push

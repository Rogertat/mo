"""Toast / status feedback heals must use Core enters-viewport, not click."""

from __future__ import annotations

from core.heal.launch.core.launch_rule_scope import (
    is_feedback_impression_interaction,
    resolve_element_selector_for_heal,
)
from core.platform.launch.rule_components import (
    DELEGATE_CORE_CLICK,
    DELEGATE_CORE_ENTERS_VIEWPORT,
    build_rule_component_payloads,
    components_from_rule_payloads,
    heal_uses_click_trigger,
    heal_uses_impression_inject_trigger,
)


def test_toast_selector_includes_notification():
    sel = resolve_element_selector_for_heal("toast_notifications", {})
    assert "toast" in sel.lower()
    assert "notification" in sel.lower()


def test_toast_is_feedback_impression():
    assert is_feedback_impression_interaction("toast_notifications") is True
    assert is_feedback_impression_interaction("confirmation_dialogs") is False


def test_toast_inject_uses_enters_viewport_not_click():
    rule = {
        "name": "Toast heal",
        "trigger_mode": "inject",
        "interaction_filter_key": "toast_notifications",
        "element_selector": '.toast, .notification, [class*="toast" i]',
        "heal_datalayer_push_source": "adobeDataLayer.push({event:'toast'});",
        "trigger_type": "Click",
        "event_datalayer_name": "toast_notifications",
        "beacon_type": "link",
        "link_type": "o",
        "link_name": "Toast",
    }
    assert heal_uses_impression_inject_trigger(rule) is True
    assert heal_uses_click_trigger(rule) is False

    payloads = build_rule_component_payloads(
        rule,
        rule_id="RL1",
        extension_ids={
            "client-data-layer": "EX-cdl",
            "adobe-analytics": "EX-aa",
            "core": "EX-core",
        },
        data_elements_map={},
    )
    rows = components_from_rule_payloads(payloads)
    delegates = [p["delegate_descriptor_id"] for p in rows]
    assert DELEGATE_CORE_ENTERS_VIEWPORT in delegates
    assert DELEGATE_CORE_CLICK not in delegates
    event = next(
        p for p in rows if p["delegate_descriptor_id"] == DELEGATE_CORE_ENTERS_VIEWPORT
    )
    assert event["settings"]["frequency"] == "firstEntry"
    assert "toast" in event["settings"]["elementSelector"].lower()

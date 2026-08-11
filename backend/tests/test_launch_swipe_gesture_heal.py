"""Swipe / gesture heals must use Core custom-code (real swipe), not Core Click."""

from __future__ import annotations

from core.heal.launch.core.launch_rule_scope import (
    is_gesture_interaction,
    resolve_element_selector_for_heal,
)
from core.platform.aep_websdk.rules import gesture_swipe_event_source
from core.platform.launch.rule_components import (
    DELEGATE_CORE_CLICK,
    DELEGATE_CORE_CUSTOM_CODE_EVENT,
    build_rule_component_payloads,
    components_from_rule_payloads,
    heal_uses_click_trigger,
    heal_uses_gesture_inject_trigger,
)


def test_swipe_selector_is_carousel_surface_not_arrow_only():
    sel = resolve_element_selector_for_heal("swipe", {}).lower()
    assert "swiper" in sel or "carousel" in sel
    assert "swiper-button-next" not in sel


def test_swipe_is_gesture_interaction():
    assert is_gesture_interaction("swipe") is True
    assert is_gesture_interaction("drag_and_drop") is True
    assert is_gesture_interaction("cta") is False


def test_swipe_proof_replays_real_drag_not_click():
    from core.heal.gesture_proof import PROOF_SWIPE_JS
    from core.heal.launch.core.proof_drivers.registry import get_proof_driver_key_for_row

    assert get_proof_driver_key_for_row({"interaction_filter_key": "swipe"}) == "gesture"
    assert "pointerdown" in PROOF_SWIPE_JS
    assert "pointerup" in PROOF_SWIPE_JS
    assert "120" in PROOF_SWIPE_JS
    assert "swiper-button-next" not in PROOF_SWIPE_JS


def test_swipe_source_requires_real_drag_and_ignores_arrow_click():
    source = gesture_swipe_event_source()
    assert "touchstart" in source
    assert "pointerdown" in source
    assert "Math.abs(dx) > 40" in source
    assert "swiper-button-next" in source
    assert "__aaSwipeHealLastFireByNs" in source
    assert "addEventListener('click'" not in source


def test_swipe_inject_uses_custom_code_not_click():
    rule = {
        "name": "Swipe heal",
        "trigger_mode": "inject",
        "interaction_filter_key": "swipe",
        "element_selector": ".swiper, .slick-slider, [class*='carousel']",
        "heal_datalayer_push_source": "adobeDataLayer.push({event:'swipe'});",
        "trigger_type": "Click",
        "event_datalayer_name": "swipe",
        "beacon_type": "link",
        "link_type": "o",
        "link_name": "Swipe",
    }
    assert heal_uses_gesture_inject_trigger(rule) is True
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
    assert DELEGATE_CORE_CUSTOM_CODE_EVENT in delegates
    assert DELEGATE_CORE_CLICK not in delegates
    event = next(
        p for p in rows if p["delegate_descriptor_id"] == DELEGATE_CORE_CUSTOM_CODE_EVENT
    )
    source = str(event["settings"]["source"])
    assert "touchstart" in source
    assert "Math.abs(dx) > 40" in source
    assert "swiper-button-next" in source
    assert source.count("trigger()") >= 1

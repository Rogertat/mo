"""AEP Auto Heal — remaining Navigation (5) + Gesture (5) recipes for the UI 67 set."""

from __future__ import annotations

import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    _AEP_FILTER_KEY_RECIPE,
    aep_fix_action_payload,
    resolve_aep_recipe,
    stamp_heal_supported,
)
from core.platform.aep_websdk.rules import (
    CORE_CLICK_EVENT_DELEGATE,
    CORE_CUSTOM_CODE_EVENT_DELEGATE,
    default_event_settings,
    event_delegate_for_trigger,
    event_settings_for,
)

NAV_CLICK_SHAPED = {
    "aep_menu_navigation_tracking": "menuclick",
    "aep_breadcrumb_navigation_tracking": "breadcrumbclick",
    "aep_pagination_tracking": "paginationclick",
    "aep_sidebar_navigation_tracking": "sidebarclick",
    "aep_anchor_link_navigation_tracking": "anchorclick",
}

GESTURE_RECIPES = {
    "aep_swipe_tracking": ("gestureswipe", "web.gesture.swipe", "Swipe"),
    "aep_drag_and_drop_tracking": ("gesturedrag", "web.gesture.dragDrop", "Drag and drop"),
    "aep_pinch_zoom_tracking": ("gesturepinch", "web.gesture.pinchZoom", "Pinch zoom"),
    "aep_pull_to_refresh_tracking": (
        "gesturepull",
        "web.gesture.pullToRefresh",
        "Pull to refresh",
    ),
    "aep_long_press_tracking": ("gesturelongpress", "web.gesture.longPress", "Long press"),
}

FILTER_KEY_TO_RECIPE = {
    "menu_navigation": "aep_menu_navigation_tracking",
    "breadcrumb_navigation": "aep_breadcrumb_navigation_tracking",
    "pagination": "aep_pagination_tracking",
    "sidebar_navigation": "aep_sidebar_navigation_tracking",
    "anchor_link_navigation": "aep_anchor_link_navigation_tracking",
    "category_selection": "aep_filter_tracking",
    "swipe": "aep_swipe_tracking",
    "drag_and_drop": "aep_drag_and_drop_tracking",
    "pinch_zoom": "aep_pinch_zoom_tracking",
    "pull_to_refresh": "aep_pull_to_refresh_tracking",
    "long_press": "aep_long_press_tracking",
}


@pytest.mark.parametrize("recipe_id, trigger", sorted(NAV_CLICK_SHAPED.items()))
def test_nav_recipes_are_link_clicks_with_scoped_triggers(recipe_id, trigger):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["xdm_value"] == 1
    assert recipe["trigger"] == trigger
    assert event_delegate_for_trigger(trigger) == CORE_CLICK_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert "elementSelector" in settings
    assert settings["elementSelector"].strip()


@pytest.mark.parametrize("recipe_id, expected", sorted(GESTURE_RECIPES.items()))
def test_gesture_recipes_use_custom_code_and_isolated_event_types(recipe_id, expected):
    trigger, event_type, name = expected
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["event_type"] == event_type
    assert recipe["web_interaction_name"] == name
    assert recipe["xdm_path"] == ""
    assert recipe["trigger"] == trigger
    assert event_delegate_for_trigger(trigger) == CORE_CUSTOM_CODE_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert "source" in settings
    assert "trigger()" in settings["source"]
    overridden = event_settings_for(trigger, ".custom-gesture")
    assert "source" in overridden
    assert ".custom-gesture" in overridden["source"] or "custom-gesture" in overridden["source"]


@pytest.mark.parametrize("filter_key, recipe_id", sorted(FILTER_KEY_TO_RECIPE.items()))
def test_filter_keys_resolve_to_nav_or_gesture_recipes(filter_key, recipe_id):
    assert _AEP_FILTER_KEY_RECIPE.get(filter_key) == recipe_id
    assert resolve_aep_recipe(f"{filter_key}_tracking") == recipe_id
    assert resolve_aep_recipe(f"cdp_aep_websdk_{filter_key}") == recipe_id
    assert resolve_aep_recipe(f"cdp_aep_websdk_{filter_key}_1") == recipe_id


def test_anchor_link_does_not_fall_through_to_generic_click_recipe():
    assert resolve_aep_recipe("anchor_link_navigation_tracking") == (
        "aep_anchor_link_navigation_tracking"
    )


def test_fix_action_payload_for_nav_and_gesture():
    nav = aep_fix_action_payload("menu_navigation", "missing_tracking")
    assert nav is not None
    assert nav["recipe_id"] == "aep_menu_navigation_tracking"
    assert nav["trigger"] == "menuclick"

    gesture = aep_fix_action_payload("swipe", "missing_tracking")
    assert gesture is not None
    assert gesture["recipe_id"] == "aep_swipe_tracking"
    assert gesture["trigger"] == "gestureswipe"


def test_stamp_heal_supported_for_remaining_ten_ui_keys():
    keys = [
        "menu_navigation",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    ]
    rows = [
        {
            "scenario_id": f"cdp_aep_websdk_{key}",
            "interaction_filter_key": key,
            "gap_code": "missing_tracking",
            "section_heading": "Hero",
            "control_label": key,
        }
        for key in keys
    ]
    stamped = stamp_heal_supported(rows)
    assert all(row.get("heal_supported") is True for row in stamped)


def test_registry_filter_keys_have_aep_heal_recipes():
    """Active registry keys should resolve via ``_AEP_FILTER_KEY_RECIPE`` (heal completeness)."""
    import json
    from pathlib import Path

    registry_path = (
        Path(__file__).resolve().parents[1]
        / "core"
        / "constants"
        / "audit_interaction_registry.json"
    )
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    keys = [item["key"] for item in data.get("filter_keys", []) if item.get("key")]
    missing = [key for key in keys if key not in _AEP_FILTER_KEY_RECIPE]
    assert missing == [], f"AEP heal map missing filter keys: {missing}"

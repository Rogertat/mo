"""Recipe families WBS 9.3 (fieldChange + siteSearch), 9.4 (linkClicks-reuse core) and
9.5 (templated tail) — 13 recipes.

Design invariants pinned here:
* Contract-shaped where the shipped contract is honest (linkClicks + required dynamic name).
* Honest custom eventTypes (fieldChange / fileUpload / impressions) NEVER ride the linkClicks
  metric, so they cannot false-PASS a click contract's capture window.
* PII guards: field identifiers / value tokens only; file uploads never leak the file name.
"""

import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    aep_fix_action_payload,
    build_aep_heal_plan,
    resolve_aep_recipe,
)
from core.platform.aep_websdk.rules import (
    CORE_CHANGE_EVENT_DELEGATE,
    CORE_CLICK_EVENT_DELEGATE,
    CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    build_xdm_data_element_payload,
    default_event_settings,
    event_delegate_for_trigger,
    event_settings_for,
)
from util.aep_xdm_utils import has_web_interaction_link_click, push_is_xdm_interaction

CLICK_SHAPED = {
    # recipe id -> trigger (all: linkClicks event + %this.@cleanText% name)
    "aep_filter_tracking": "filterselect",
    "aep_sort_selection_tracking": "sortselect",
    "aep_modal_tracking": "modalclick",
    "aep_carousel_tracking": "carouselclick",
    "aep_tab_tracking": "tabclick",
    "aep_multi_select_tracking": "multiselectchange",
    "aep_side_drawer_tracking": "drawerclick",
    "aep_hamburger_menu_tracking": "hamburgerclick",
}

NON_CLICK = {
    # recipe id -> (event_type, name_token)
    "aep_checkbox_tracking": ("web.webinteraction.fieldChange", "%this.name%"),
    "aep_radio_tracking": ("web.webinteraction.fieldChange", "%this.value%"),
    "aep_file_upload_tracking": ("web.webinteraction.fileUpload", "%this.name%"),
    "aep_popup_impression_tracking": ("web.popup.impression", "Popup impression"),
    "aep_overlay_impression_tracking": ("web.overlay.impression", "Overlay impression"),
}


@pytest.mark.parametrize("recipe_id, trigger", sorted(CLICK_SHAPED.items()))
def test_click_shaped_recipes(recipe_id, trigger):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    # Conformant metric: {"value": 1}, not a serialized %event% object (live-found 2026-07-12:
    # the CTA-strict verdict fails on "linkClicks.value is missing or not 1").
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["xdm_value"] == 1
    assert recipe["web_interaction_name"] == "%AEP Heal - Click Name%"  # shared resolver DE
    assert recipe["trigger"] == trigger


def test_video_recipe_uses_media_delegate_and_id_name():
    recipe = AEP_HEAL_RECIPES["aep_video_play_tracking"]
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    assert recipe["web_interaction_name"] == "%this.id%"  # a <video> has no text
    assert event_delegate_for_trigger("mediaplay") == "core::events::media-play"
    assert default_event_settings("mediaplay")["elementSelector"] == "video"


@pytest.mark.parametrize("recipe_id, expected", sorted(NON_CLICK.items()))
def test_non_click_recipes_are_click_isolated(recipe_id, expected):
    event_type, name = expected
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["event_type"] == event_type
    assert recipe["web_interaction_name"] == name
    assert recipe["xdm_path"] == ""  # no linkClicks metric — click-contract isolation
    assert recipe["web_interaction_type"] == "other"
    push = {
        "event": event_type,
        "web": {"webInteraction": {"type": "other", "name": "x"}},
    }
    assert push_is_xdm_interaction(push)
    assert not has_web_interaction_link_click([push])


def test_file_upload_never_leaks_the_file_name():
    # %this.value% on input[type=file] resolves to C:\fakepath\<filename> — a PII leak.
    recipe = AEP_HEAL_RECIPES["aep_file_upload_tracking"]
    assert "%this.value%" not in str(recipe)
    assert recipe["web_interaction_name"] == "%this.name%"


@pytest.mark.parametrize(
    "trigger, delegate, fragment",
    [
        ("filterselect", CORE_CLICK_EVENT_DELEGATE, "[data-filter]"),
        ("sortselect", CORE_CHANGE_EVENT_DELEGATE, 'select[id*="sort" i]'),
        ("checkboxchange", CORE_CHANGE_EVENT_DELEGATE, ':not([name*="consent" i])'),
        ("radiochange", CORE_CHANGE_EVENT_DELEGATE, 'input[type="radio"]'),
        ("modalclick", CORE_CLICK_EVENT_DELEGATE, '[role="dialog"] button'),
        # ARIA's confirmation-dialog role — live miss 2026-07-13 (Confirmation dialogs
        # stayed FAIL with the rule deployed because the confirm card was role=alertdialog).
        ("modalclick", CORE_CLICK_EVENT_DELEGATE, '[role="alertdialog"] button'),
        ("popupclick", CORE_CLICK_EVENT_DELEGATE, "[data-apply-modal]"),
        ("popupclick", CORE_CLICK_EVENT_DELEGATE, "button[data-product]"),
        ("carouselclick", CORE_CLICK_EVENT_DELEGATE, ".slick-arrow"),
        ("tabclick", CORE_CLICK_EVENT_DELEGATE, '[role="tab"]'),
        ("multiselectchange", CORE_CHANGE_EVENT_DELEGATE, "select[multiple]"),
        ("drawerclick", CORE_CLICK_EVENT_DELEGATE, "[data-drawer]"),
        ("hamburgerclick", CORE_CLICK_EVENT_DELEGATE, 'button[class*="hamburger" i]'),
        ("fileupload", CORE_CHANGE_EVENT_DELEGATE, 'input[type="file"]'),
        ("popupimpression", CORE_ENTERS_VIEWPORT_EVENT_DELEGATE, '[class*="popup" i]'),
        ("overlayimpression", CORE_ENTERS_VIEWPORT_EVENT_DELEGATE, '[class*="overlay" i]'),
    ],
)
def test_trigger_delegates_and_selectors(trigger, delegate, fragment):
    assert event_delegate_for_trigger(trigger) == delegate
    assert fragment in default_event_settings(trigger)["elementSelector"]


@pytest.mark.parametrize(
    "trigger",
    ["popupimpression", "overlayimpression"],
)
def test_impressions_are_flood_capped(trigger):
    assert default_event_settings(trigger)["frequency"] == "firstEntry"


def test_hover_delay_meets_core_schema_minimum():
    """Core's hover delegate schema requires delay >= 1 (oneOf number, minimum 1). delay: 0
    shipped out-of-contract and the delegate NEVER fired — proven live 2026-07-13 with zero
    beacons on trusted dwell+wiggle hovers; schema pulled from the live extension package."""
    delay = default_event_settings("mouseover")["delay"]
    assert isinstance(delay, (int, float)) and delay >= 1


def test_hover_selector_override_preserves_delay():
    """Heal passes a scoped elementSelector; delay must survive or Core Hover never fires."""
    settings = event_settings_for(
        "mouseover",
        '.blog-card img, [class*="blog-card"] img',
    )
    assert settings["elementSelector"].startswith(".blog-card img")
    assert isinstance(settings.get("delay"), (int, float)) and settings["delay"] >= 1


def test_toastimpression_selector_override_preserves_frequency():
    settings = event_settings_for("toastimpression", ".notification, .toast")
    assert settings["elementSelector"] == ".notification, .toast"
    assert settings.get("frequency") == "firstEntry"


@pytest.mark.parametrize(
    "filter_key, expected",
    [
        ("filters", "aep_filter_tracking"),
        ("sort_selection", "aep_sort_selection_tracking"),
        ("checkbox_selection", "aep_checkbox_tracking"),
        ("radio_button_selection", "aep_radio_tracking"),
        ("modal_interaction", "aep_modal_tracking"),
        ("confirmation_dialogs", "aep_modal_tracking"),  # dialog extension shares the recipe
        ("carousel_slider", "aep_carousel_tracking"),
        ("video_play_pause", "aep_video_play_tracking"),
        ("tabs", "aep_tab_tracking"),
        ("multi_select_dropdown", "aep_multi_select_tracking"),
        ("side_drawer", "aep_side_drawer_tracking"),
        ("hamburger_menu", "aep_hamburger_menu_tracking"),
        ("file_upload", "aep_file_upload_tracking"),
        ("fullscreen_overlay", "aep_overlay_impression_tracking"),
        ("popup", "aep_popup_tracking"),
    ],
)
def test_filter_key_bridge(filter_key, expected):
    payload = aep_fix_action_payload(filter_key, "missing_tracking")
    assert payload is not None
    assert payload["recipe_id"] == expected


@pytest.mark.parametrize(
    "scenario_id, expected",
    [
        # order-sensitive: these contain "click"/"form" and must beat the generic fallbacks
        ("carousel_click_tracking", "aep_carousel_tracking"),
        ("tab_click_tracking", "aep_tab_tracking"),
        ("modal_click_tracking", "aep_modal_tracking"),
        ("confirmation_dialog_tracking", "aep_modal_tracking"),
        ("file_upload_form_tracking", "aep_file_upload_tracking"),
        ("filter_selection_tracking", "aep_filter_tracking"),
        ("checkbox_selection_tracking", "aep_checkbox_tracking"),
        ("radio_button_tracking", "aep_radio_tracking"),
        ("hamburger_menu_tracking", "aep_hamburger_menu_tracking"),
        ("video_play_pause_tracking", "aep_video_play_tracking"),
        ("multi_select_dropdown_tracking", "aep_multi_select_tracking"),
        ("side_drawer_tracking", "aep_side_drawer_tracking"),
        ("fullscreen_overlay_tracking", "aep_overlay_impression_tracking"),
        ("popup_impression_tracking", "aep_popup_impression_tracking"),
        ("popup_tracking", "aep_popup_tracking"),
        ("sort_selection_tracking", "aep_sort_selection_tracking"),
    ],
)
def test_keyword_routing(scenario_id, expected):
    assert resolve_aep_recipe(scenario_id) == expected


def test_build_plan_all_families_group_cleanly():
    scenario_ids = sorted(CLICK_SHAPED) + sorted(NON_CLICK) + ["aep_video_play_tracking"]
    plan = build_aep_heal_plan(None, {"scenario_ids": scenario_ids})
    assert sorted(f["recipe_id"] for f in plan["fixes"]) == sorted(scenario_ids)
    assert plan["skipped_scenarios"] == []


def test_data_element_payload_carries_conformant_link_click_metric():
    import json

    recipe = AEP_HEAL_RECIPES["aep_tab_tracking"]
    payload = build_xdm_data_element_payload(
        recipe["data_element_name"], "EX1", recipe["xdm_path"], recipe["event_type"],
        web_interaction_name=recipe["web_interaction_name"],
        xdm_value=recipe["xdm_value"],
    )
    data = json.loads(payload["data"]["attributes"]["settings"])["data"]
    # Exactly alloy auto-collection's shape: linkClicks {"value": 1}, never "%event%".
    assert data["web"]["webInteraction"]["linkClicks"] == {"value": 1}
    assert "%event%" not in json.dumps(data)


def test_data_element_payload_round_trip_for_field_change():
    import json

    recipe = AEP_HEAL_RECIPES["aep_radio_tracking"]
    payload = build_xdm_data_element_payload(
        recipe["data_element_name"], "EX1", recipe["xdm_path"], recipe["event_type"],
        web_interaction_type=recipe["web_interaction_type"],
        web_interaction_name=recipe["web_interaction_name"],
    )
    data = json.loads(payload["data"]["attributes"]["settings"])["data"]
    assert data["eventType"] == "web.webinteraction.fieldChange"
    assert data["web"]["webInteraction"]["name"] == "%this.value%"
    assert "linkClicks" not in data["web"]["webInteraction"]


def test_click_name_resolver_source_is_pii_safe_and_climbs():
    from core.platform.aep_websdk.rules import (
        CLICK_NAME_DATA_ELEMENT,
        CLICK_NAME_TOKEN,
        build_custom_code_data_element_payload,
        click_name_resolver_source,
    )
    import json as _json

    source = click_name_resolver_source()
    # Climbs to the nearest actionable ancestor (image-wrapped anchors bind to the img).
    assert "closest" in source
    # Fallback chain: text -> aria-label/title -> img alt -> href leaf.
    for fragment in ("textContent", "aria-label", "img[alt]", "href"):
        assert fragment in source
    # Disambiguates duplicate CTAs via data-product / card / nearest heading walk-up.
    assert "data-product" in source
    assert "product-card" in source
    assert "team-card" in source
    assert "previousElementSibling" in source
    # PII guard: never reads form field values (``.value`` on inputs).
    assert "el.value" not in source
    assert "input.value" not in source
    assert CLICK_NAME_TOKEN == f"%{CLICK_NAME_DATA_ELEMENT}%"

    payload = build_custom_code_data_element_payload(CLICK_NAME_DATA_ELEMENT, "EXCORE", source)
    attrs = payload["data"]["attributes"]
    assert attrs["delegate_descriptor_id"] == "core::dataElements::custom-code"
    assert _json.loads(attrs["settings"])["source"] == source
    assert payload["data"]["relationships"]["extension"]["data"]["id"] == "EXCORE"

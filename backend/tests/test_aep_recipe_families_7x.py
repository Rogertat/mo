"""Backlog-13 AEP recipes (WBS 7.x tail, 2026-07-13) — the last recipe-less detection keys.

Three proven templates: fieldChange (text/date/OTP entry), linkClicks click (alert popup,
tooltip, image zoom, lightbox, gallery, toast, password toggle, OTP verify) and statusMessage
impressions (loading indicators, progress bars). Locks in:

* payload shapes per family (incl. the click-metric literal + required name),
* HARD PII guards — %this.value% appears in NO backlog recipe (typed text is user data,
  OTP digits are credentials); impression names are deploy-time constants,
* resolution: the EXACT scenario ids the audit emits + the filter keys + keyword-collision
  ordering (hover_tooltip stays on the hover recipe, otp_verification beats "otp", …),
* trigger→delegate mappings + selector settings, with pairwise-disjoint selectors inside
  each planned live batch (the strict attribution guard depends on it),
* the click-name resolver's own-alt branch (image-only controls must not send name='').
"""
import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    aep_scenario_is_healable,
    build_aep_heal_plan,
    resolve_aep_recipe,
    stamp_heal_supported,
)
from core.platform.aep_websdk.rules import (
    CLICK_NAME_TOKEN,
    CORE_CHANGE_EVENT_DELEGATE,
    CORE_CLICK_EVENT_DELEGATE,
    CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    build_xdm_data_element_payload,
    click_name_resolver_source,
    default_event_settings,
    event_delegate_for_trigger,
)

INPUT_RECIPES = {
    "aep_text_input_tracking": "textinput",
    "aep_date_picker_tracking": "datechange",
    "aep_otp_input_tracking": "otpchange",
}
CLICK_RECIPES = {
    "aep_alert_popup_tracking": "alertpopupclick",
    "aep_tooltip_tracking": "tooltipclick",
    "aep_image_zoom_tracking": "imagezoomclick",
    "aep_lightbox_tracking": "lightboxclick",
    "aep_gallery_tracking": "galleryclick",
    "aep_password_toggle_tracking": "passwordtoggleclick",
    "aep_otp_verification_tracking": "otpverifyclick",
}
# Toast keeps linkClicks XDM (click-contract compatible) but fires on enters-viewport.
TOAST_IMPRESSION_RECIPES = {
    "aep_toast_tracking": "toastimpression",
}
IMPRESSION_RECIPES = {
    "aep_loading_indicator_tracking": ("loadingimpression", "web.statusMessage.loading"),
    "aep_progress_bar_tracking": ("progressimpression", "web.statusMessage.progress"),
}
ALL_BACKLOG_RECIPES = {
    **INPUT_RECIPES,
    **CLICK_RECIPES,
    **TOAST_IMPRESSION_RECIPES,
    **{k: v[0] for k, v in IMPRESSION_RECIPES.items()},
}

# The EXACT scenario ids the audit emits for these rows (bench artifacts, 2026-07-13).
SCENARIO_TO_RECIPE = {
    "text_input_tracking": "aep_text_input_tracking",
    "date_picker_tracking": "aep_date_picker_tracking",
    "otp_input_tracking": "aep_otp_input_tracking",
    "alert_popup_tracking": "aep_alert_popup_tracking",
    "tooltip_tracking": "aep_tooltip_tracking",
    "image_zoom_tracking": "aep_image_zoom_tracking",
    "lightbox_interaction_tracking": "aep_lightbox_tracking",
    "gallery_interaction_tracking": "aep_gallery_tracking",
    "toast_notifications_tracking": "aep_toast_tracking",
    "password_toggle_tracking": "aep_password_toggle_tracking",
    "otp_verification_tracking": "aep_otp_verification_tracking",
    "loading_indicators_tracking": "aep_loading_indicator_tracking",
    "progress_bars_tracking": "aep_progress_bar_tracking",
}

FILTER_KEY_TO_RECIPE = {
    "text_input": "aep_text_input_tracking",
    "date_picker": "aep_date_picker_tracking",
    "otp_input": "aep_otp_input_tracking",
    "alert_popup": "aep_alert_popup_tracking",
    "tooltip": "aep_tooltip_tracking",
    "image_zoom": "aep_image_zoom_tracking",
    "lightbox_interaction": "aep_lightbox_tracking",
    "gallery_interaction": "aep_gallery_tracking",
    "toast_notifications": "aep_toast_tracking",
    "password_toggle": "aep_password_toggle_tracking",
    "otp_verification": "aep_otp_verification_tracking",
    "loading_indicators": "aep_loading_indicator_tracking",
    "progress_bars": "aep_progress_bar_tracking",
}

# The live closure batches (close_recipe_group.py) — selector disjointness is asserted
# per batch below because the strict attribution guard depends on it.
LIVE_BATCHES = {
    "input_fields": ["aep_text_input_tracking", "aep_date_picker_tracking",
                     "aep_otp_input_tracking"],
    "overlay_auth_tail": ["aep_alert_popup_tracking", "aep_tooltip_tracking",
                          "aep_password_toggle_tracking", "aep_otp_verification_tracking"],
    "media_tail": ["aep_image_zoom_tracking", "aep_lightbox_tracking",
                   "aep_gallery_tracking"],
    "feedback_tail": ["aep_toast_tracking", "aep_loading_indicator_tracking",
                      "aep_progress_bar_tracking"],
}


# --------------------------------------------------------------------------- #
# Family shapes
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("recipe_id,trigger", sorted(INPUT_RECIPES.items()))
def test_input_family_shape(recipe_id, trigger):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["trigger"] == trigger
    assert recipe["event_type"] == "web.webinteraction.fieldChange"
    # Click-contract isolation: no linkClicks metric on a non-click eventType.
    assert recipe["xdm_path"] == ""
    assert recipe["web_interaction_type"] == "other"
    # PII guard: the FIELD identifier, never the typed value.
    assert recipe["web_interaction_name"] == "%this.name%"
    assert event_delegate_for_trigger(trigger) == CORE_CHANGE_EVENT_DELEGATE
    assert default_event_settings(trigger)["elementSelector"]


@pytest.mark.parametrize("recipe_id,trigger", sorted(CLICK_RECIPES.items()))
def test_click_family_shape(recipe_id, trigger):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["trigger"] == trigger
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    # The CTA-strict verdict needs linkClicks.value == 1 (live-found 2026-07-12).
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["xdm_value"] == 1
    # Required-name contract satisfied via the shared click-name resolver.
    assert recipe["web_interaction_name"] == CLICK_NAME_TOKEN
    assert event_delegate_for_trigger(trigger) == CORE_CLICK_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert settings["elementSelector"]
    assert settings.get("bubbleFireIfParent") is True


@pytest.mark.parametrize("recipe_id,trigger", sorted(TOAST_IMPRESSION_RECIPES.items()))
def test_toast_impression_keeps_linkclicks_shape(recipe_id, trigger):
    """Toast appears after an action — enters-viewport, still linkClicks XDM."""
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["trigger"] == trigger
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["web_interaction_name"] == CLICK_NAME_TOKEN
    assert event_delegate_for_trigger(trigger) == CORE_ENTERS_VIEWPORT_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert settings["elementSelector"]
    assert settings.get("frequency") == "firstEntry"
    assert "notification" in settings["elementSelector"]


@pytest.mark.parametrize("recipe_id,spec", sorted(IMPRESSION_RECIPES.items()))
def test_impression_family_shape(recipe_id, spec):
    trigger, event_type = spec
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["trigger"] == trigger
    assert recipe["event_type"] == event_type
    # Same isolation rule as the statusMessage family: an impression must never be able
    # to satisfy a click contract's capture window.
    assert recipe["xdm_path"] == ""
    # Constant, PII-free names (no runtime tokens — message/DOM text never leaves).
    assert "%" not in recipe["web_interaction_name"]
    assert event_delegate_for_trigger(trigger) == CORE_ENTERS_VIEWPORT_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert settings["frequency"] == "firstEntry"


def test_no_backlog_recipe_ever_references_the_field_value():
    # Typed text is user data; OTP digits are credentials; file paths leak names. The
    # value token must not appear ANYWHERE in the backlog recipes.
    for recipe_id in ALL_BACKLOG_RECIPES:
        recipe = AEP_HEAL_RECIPES[recipe_id]
        serialized = str(sorted(recipe.items()))
        assert "%this.value%" not in serialized, recipe_id


def test_click_metric_payload_carries_the_literal_value():
    recipe = AEP_HEAL_RECIPES["aep_password_toggle_tracking"]
    payload = build_xdm_data_element_payload(
        "DE", "EX1", recipe["xdm_path"], recipe["event_type"],
        web_interaction_name=recipe["web_interaction_name"],
        xdm_value=recipe.get("xdm_value"),
    )
    import json
    settings = json.loads(payload["data"]["attributes"]["settings"])
    assert settings["data"]["web"]["webInteraction"]["linkClicks"] == {"value": 1}
    assert settings["data"]["web"]["webInteraction"]["name"] == CLICK_NAME_TOKEN


# --------------------------------------------------------------------------- #
# Resolution: scenario ids, filter keys, keyword collisions
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("scenario_id,recipe_id", sorted(SCENARIO_TO_RECIPE.items()))
def test_real_scenario_ids_resolve(scenario_id, recipe_id):
    assert resolve_aep_recipe(scenario_id) == recipe_id
    assert aep_scenario_is_healable(scenario_id) is True


def test_filter_key_bridge_covers_all_13():
    from core.heal.aep.plan import _AEP_FILTER_KEY_RECIPE

    for filter_key, recipe_id in FILTER_KEY_TO_RECIPE.items():
        assert _AEP_FILTER_KEY_RECIPE.get(filter_key) == recipe_id, filter_key


def test_keyword_collisions_stay_safe():
    # hover_tooltip is a HOVER key — the hover family must keep it.
    assert resolve_aep_recipe("hover_tooltip_tracking") == "aep_hover_tracking"
    assert resolve_aep_recipe("hover_zoom_probe") == "aep_hover_tracking"
    # otp_verification must not fall into the otp-input bucket.
    assert resolve_aep_recipe("otp_verification_tracking") == "aep_otp_verification_tracking"
    # A generic OTP variant falls to the input recipe (name-only payload — safe default).
    assert resolve_aep_recipe("otp_resend_tracking") == "aep_otp_input_tracking"
    # No bare-"loading"/"progress" keyword: page/download/form ids must not mis-route.
    assert resolve_aep_recipe("download_tracking") != "aep_loading_indicator_tracking"
    assert resolve_aep_recipe("page_loading_tracking") != "aep_loading_indicator_tracking"
    assert resolve_aep_recipe("form_progress_step") != "aep_progress_bar_tracking"
    # Established families keep their variants.
    assert resolve_aep_recipe("form_field_error_2") == "aep_form_field_error_tracking"
    assert resolve_aep_recipe("aep_click_tracking_classified") == "aep_button_click_tracking"


def test_stamp_heal_supported_lights_the_13_rows():
    scenarios = [{"scenario_id": sid} for sid in SCENARIO_TO_RECIPE]
    stamp_heal_supported(scenarios)
    assert all(s["heal_supported"] is True for s in scenarios)


def test_plan_fans_out_all_13_without_dedup_collapse():
    plan = build_aep_heal_plan(None, {"scenario_ids": sorted(SCENARIO_TO_RECIPE)})
    assert plan["skipped_scenarios"] == []
    assert plan["grouped_scenarios"] == []
    assert len(plan["fixes"]) == 13
    assert {f["recipe_id"] for f in plan["fixes"]} == set(SCENARIO_TO_RECIPE.values())
    # Every fix carries a unique rule + data element name (no cross-recipe sharing).
    rule_names = [f["rule_name"] for f in plan["fixes"]]
    de_names = [f["data_element_name"] for f in plan["fixes"]]
    assert len(set(rule_names)) == 13
    assert len(set(de_names)) == 13


# --------------------------------------------------------------------------- #
# Live-batch selector disjointness (the strict attribution guard depends on it)
# --------------------------------------------------------------------------- #

def _selector_rungs(recipe_id: str) -> set:
    trigger = AEP_HEAL_RECIPES[recipe_id]["trigger"]
    selector = default_event_settings(trigger)["elementSelector"]
    return {rung.strip() for rung in selector.split(",") if rung.strip()}


@pytest.mark.parametrize("batch_name,recipes", sorted(LIVE_BATCHES.items()))
def test_batch_selectors_are_pairwise_disjoint(batch_name, recipes):
    for i, first in enumerate(recipes):
        for second in recipes[i + 1:]:
            shared = _selector_rungs(first) & _selector_rungs(second)
            assert not shared, f"{batch_name}: {first} & {second} share rungs {shared}"


def test_text_input_selector_excludes_otp_shaped_boxes():
    selector = default_event_settings("textinput")["elementSelector"]
    # Bench OTP boxes are type=text + inputmode=numeric + maxlength=1 + otp-ish names —
    # the text rule must not fire on them or the input_fields batch turns ambiguous.
    assert ':not([name*="otp" i])' in selector
    assert ':not([inputmode="numeric"][maxlength="1"])' in selector


def test_loading_selector_leaves_progressbar_to_the_progress_recipe():
    loading = default_event_settings("loadingimpression")["elementSelector"]
    progress = default_event_settings("progressimpression")["elementSelector"]
    assert "progressbar" not in loading
    assert '[role="progressbar"]' in progress


# --------------------------------------------------------------------------- #
# Click-name resolver: image-only controls must resolve their own alt
# --------------------------------------------------------------------------- #

def test_resolver_reads_the_controls_own_alt():
    source = click_name_resolver_source()
    assert "el.tagName === 'IMG'" in source
    assert "getAttribute('alt')" in source
    # The child-image branch stays (buttons wrapping an img).
    assert "querySelector('img[alt]')" in source

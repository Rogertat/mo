"""Auth recipe family (WBS 9.2) — Login, Signup, Forgot password, Social login.

Contract-alignment is the load-bearing design decision here: the shipped auth blueprints
(F2-migrated) expect ``web.webinteraction.linkClicks`` and the comparator matches eventType by
strict equality, so these recipes ride linkClicks with the clicked control's text as the
dynamic ``web.webInteraction.name`` (required field in every auth contract). The spec doc's
``userAccount.*`` eventTypes are a contract redesign, deliberately not smuggled in recipe-side.
"""

import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    aep_fix_action_payload,
    build_aep_heal_plan,
    resolve_aep_recipe,
)
from core.platform.aep_websdk.rules import (
    CORE_CLICK_EVENT_DELEGATE,
    default_event_settings,
    event_delegate_for_trigger,
)

AUTH_RECIPES = {
    "aep_login_tracking": "login",
    "aep_signup_tracking": "signup",
    "aep_forgot_password_tracking": "forgotpassword",
    "aep_social_login_tracking": "sociallogin",
}


@pytest.mark.parametrize("recipe_id, trigger", sorted(AUTH_RECIPES.items()))
def test_auth_recipes_are_contract_shaped_clicks(recipe_id, trigger):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    # Strict comparator equality against the F2 auth contracts (linkClicks).
    assert recipe["event_type"] == "web.webinteraction.linkClicks"
    # The metric must be a conformant {"value": 1} — the CTA-strict verdict rejects a
    # serialized %event% object in the linkClicks slot (live-found 2026-07-12).
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["xdm_value"] == 1
    # Every auth contract requires web.webInteraction.name; the dynamic token names the
    # clicked control so beacon attribution holds.
    assert recipe["web_interaction_name"] == "%AEP Heal - Click Name%"  # shared resolver DE
    assert recipe["trigger"] == trigger
    assert event_delegate_for_trigger(trigger) == CORE_CLICK_EVENT_DELEGATE


@pytest.mark.parametrize(
    "trigger, must_match",
    [
        ("login", 'form[id*="login" i] [type="submit"]'),
        ("signup", 'form[id*="signup" i] [type="submit"]'),
        ("forgotpassword", 'a[id*="forgot" i]'),
        ("sociallogin", "[data-provider]"),
    ],
)
def test_auth_trigger_selectors(trigger, must_match):
    settings = default_event_settings(trigger)
    assert must_match in settings["elementSelector"]
    assert settings["bubbleFireIfParent"] is True


@pytest.mark.parametrize(
    "filter_key, expected",
    [
        ("login", "aep_login_tracking"),
        ("signup", "aep_signup_tracking"),
        ("forgot_password", "aep_forgot_password_tracking"),
        ("social_login", "aep_social_login_tracking"),
    ],
)
def test_auth_filter_key_bridge(filter_key, expected):
    payload = aep_fix_action_payload(filter_key, "missing_tracking")
    assert payload is not None
    assert payload["recipe_id"] == expected


@pytest.mark.parametrize(
    "filter_key, expected",
    [
        ("password_toggle", "aep_password_toggle_tracking"),
        ("otp_verification", "aep_otp_verification_tracking"),
    ],
)
def test_credential_adjacent_keys_map_with_hard_pii_guards(filter_key, expected):
    """2026-07-13 (user-directed backlog-13): these keys ARE healable now — via CLICK
    recipes that capture only the toggle/verify BUTTON's UI copy. The original concern
    stands as a hard guard: no value token may ever appear in these recipes."""
    payload = aep_fix_action_payload(filter_key, "missing_tracking")
    assert payload is not None
    assert payload["recipe_id"] == expected
    assert "%this.value%" not in str(sorted(AEP_HEAL_RECIPES[expected].items()))


@pytest.mark.parametrize(
    "scenario_id, expected",
    [
        # "social_login" contains "login" — order in the keyword table must keep these apart.
        ("social_login_tracking", "aep_social_login_tracking"),
        ("oauth_button_tracking", "aep_social_login_tracking"),
        ("forgot_password_tracking", "aep_forgot_password_tracking"),
        ("password_reset_flow", "aep_forgot_password_tracking"),
        ("signup_interaction", "aep_signup_tracking"),
        ("user_register_tracking", "aep_signup_tracking"),
        ("login_interaction_tracking", "aep_login_tracking"),
        ("signin_button", "aep_login_tracking"),
    ],
)
def test_auth_keyword_routing(scenario_id, expected):
    assert resolve_aep_recipe(scenario_id) == expected


def test_build_plan_all_four_auth_recipes():
    plan = build_aep_heal_plan(None, {"scenario_ids": sorted(AUTH_RECIPES)})
    assert sorted(f["recipe_id"] for f in plan["fixes"]) == sorted(AUTH_RECIPES)
    assert plan["skipped_scenarios"] == []


def test_click_family_recipes_carry_required_link_name():
    """Live-found 2026-07-12: every click-family AEP contract requires web.webInteraction.name,
    and the dropdown closure deploy failed missing_field because the recipe set none. Any
    Tier-1 click-shaped recipe must now name the clicked control (dynamic token) or carry a
    static descriptive name."""
    for recipe_id, recipe in AEP_HEAL_RECIPES.items():
        if recipe.get("fix_type") == "correct_firing":
            continue
        if recipe.get("event_type") != "web.webinteraction.linkClicks":
            continue
        assert str(recipe.get("web_interaction_name") or "").strip(), (
            f"{recipe_id} sends linkClicks but no web.webInteraction.name — "
            "its contract will fail missing_field"
        )

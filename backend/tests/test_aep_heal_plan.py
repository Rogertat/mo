"""Unit tests for the AEP Web SDK heal plan (services.aep_heal_plan)."""
import pytest

from services.aep_heal_plan import (
    AEP_HEAL_RECIPES,
    aep_scenario_is_healable,
    build_aep_heal_plan,
)


def test_reference_recipe_present():
    assert "aep_button_click_tracking" in AEP_HEAL_RECIPES
    recipe = AEP_HEAL_RECIPES["aep_button_click_tracking"]
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks"
    assert recipe["trigger"] == "click"


def test_scenario_is_healable():
    assert aep_scenario_is_healable("aep_button_click_tracking") is True
    assert aep_scenario_is_healable("aep_tracking_stability") is False
    assert aep_scenario_is_healable("") is False


def test_build_plan_button_click():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    assert plan["flow"] == "aep_websdk_heal"
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["scenario_id"] == "aep_button_click_tracking"
    assert fix["xdm_path"] == "web.webInteraction.linkClicks"
    assert fix["event_type"] == "web.webinteraction.linkClicks"
    assert fix["trigger"] == "click"
    assert plan["skipped_scenarios"] == []


def test_build_plan_skips_unknown_scenarios():
    plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_tracking_stability", "aep_button_click_tracking"]}
    )
    assert len(plan["fixes"]) == 1
    assert plan["fixes"][0]["scenario_id"] == "aep_button_click_tracking"
    assert "aep_tracking_stability" in plan["skipped_scenarios"]


def test_build_plan_dedupes_repeated_scenarios():
    plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_button_click_tracking", "aep_button_click_tracking"]}
    )
    assert len(plan["fixes"]) == 1


def test_build_plan_empty_context():
    plan = build_aep_heal_plan({}, {})
    assert plan["fixes"] == []
    assert plan["skipped_scenarios"] == []


@pytest.mark.parametrize(
    "scenario,event_type,trigger",
    [
        ("aep_page_view", "web.webpagedetails.pageViews", "pageload"),
        ("aep_form_submit_classified", "web.webinteraction.formSubmit", "submit"),
        ("aep_internal_search_classified", "search", "submit"),
        ("aep_scroll_depth", "web.webinteraction.scroll", "scroll"),
        ("aep_commerce_events_classified", "commerce.productViews", "pageload"),
    ],
)
def test_tier1_recipe_shapes(scenario, event_type, trigger):
    assert aep_scenario_is_healable(scenario)
    plan = build_aep_heal_plan({}, {"scenario_ids": [scenario]})
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["scenario_id"] == scenario
    assert fix["event_type"] == event_type
    assert fix["trigger"] == trigger
    assert fix["xdm_path"]
    assert fix["data_element_name"] and fix["rule_name"]


def test_build_plan_multiple_tier1_scenarios():
    ids = ["aep_button_click_tracking", "aep_page_view", "aep_scroll_depth"]
    plan = build_aep_heal_plan({}, {"scenario_ids": ids})
    assert len(plan["fixes"]) == 3
    assert plan["skipped_scenarios"] == []


def test_hover_recipe_is_healable():
    assert aep_scenario_is_healable("aep_hover_tracking")
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_hover_tracking"]})
    fix = plan["fixes"][0]
    assert fix["trigger"] == "mouseover"
    assert fix["event_type"] == "web.webinteraction.linkClicks"


@pytest.mark.parametrize(
    "scenario,correction",
    [("aep_duplicate_events", "dedupe"), ("aep_excessive_firing", "throttle")],
)
def test_tier2_firing_recipes_are_corrections(scenario, correction):
    assert aep_scenario_is_healable(scenario)
    plan = build_aep_heal_plan({}, {"scenario_ids": [scenario]})
    fix = plan["fixes"][0]
    assert fix["fix_type"] == "correct_firing"
    assert fix["correction"] == correction
    assert "xdm_path" not in fix  # corrections modify an existing rule — no new data element


def test_resolve_recipe_exact_alias_keyword_and_none():
    from services.aep_heal_plan import resolve_aep_recipe

    assert resolve_aep_recipe("aep_button_click_tracking") == "aep_button_click_tracking"      # exact
    assert resolve_aep_recipe("aep_click_tracking_classified") == "aep_button_click_tracking"  # alias
    assert resolve_aep_recipe("aep_form_interaction_tracking") == "aep_form_submit_classified" # alias
    assert resolve_aep_recipe("aep_some_new_scroll_variant") == "aep_scroll_depth"             # keyword
    # deferred / infrastructure / empty -> no recipe
    assert resolve_aep_recipe("aep_form_start_tracking") is None
    assert resolve_aep_recipe("aep_alloy_launch") is None
    assert resolve_aep_recipe("aep_config_id") is None
    assert resolve_aep_recipe("aep_tracking_stability") is None
    assert resolve_aep_recipe("") is None


def test_build_plan_heals_variant_label():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_click_tracking_classified"]})
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["scenario_id"] == "aep_click_tracking_classified"   # detected label preserved
    assert fix["recipe_id"] == "aep_button_click_tracking"          # mapped to the click recipe
    assert fix["trigger"] == "click"


def test_build_plan_dedupes_variants_of_same_interaction():
    plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_button_click_tracking", "aep_click_tracking_classified"]}
    )
    assert len(plan["fixes"]) == 1
    assert plan["fixes"][0]["recipe_id"] == "aep_button_click_tracking"

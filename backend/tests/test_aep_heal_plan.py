"""Unit tests for the AEP Web SDK heal plan (services.aep_heal_plan)."""
import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    aep_scenario_is_healable,
    build_aep_heal_plan,
)


def test_reference_recipe_present():
    assert "aep_button_click_tracking" in AEP_HEAL_RECIPES
    recipe = AEP_HEAL_RECIPES["aep_button_click_tracking"]
    # Conformant metric (2026-07-12): linkClicks carries a literal {"value": 1} via xdm_value —
    # the CTA-strict verdict rejects a serialized %event% object in the measure slot.
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert recipe["xdm_value"] == 1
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
    assert fix["xdm_path"] == "web.webInteraction.linkClicks.value"
    assert fix["xdm_value"] == 1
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
        ("aep_scroll_depth", "web.webinteraction.scroll", "scroll"),
        ("aep_horizontal_scroll", "web.webinteraction.scroll", "horizontalscroll"),
        ("aep_commerce_events_classified", "commerce.productViews", "pageload"),
        ("aep_form_field_error_tracking", "web.webinteraction.formError", "change"),
        ("aep_form_load_tracking", "web.webinteraction.formView", "formview"),
        # Item 6 (2026-07-05): abandon upgraded from the blur/click approximation to a
        # custom-code EVENT with started/submitted tracking (fires only on real abandons).
        ("aep_form_abandon_tracking", "web.webinteraction.formAbandon", "formabandon"),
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


def test_scroll_recipe_stamps_percent_milestone_token():
    from core.platform.aep_websdk.rules import SCROLL_PERCENT_TOKEN

    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_scroll_depth"]})
    fix = plan["fixes"][0]
    assert fix["web_interaction_name"] == SCROLL_PERCENT_TOKEN
    assert fix["web_interaction_type"] == "other"


def test_horizontal_scroll_recipe_uses_horizontal_trigger():
    from core.platform.aep_websdk.rules import SCROLL_PERCENT_TOKEN
    from core.heal.aep.plan import resolve_aep_recipe

    assert resolve_aep_recipe("horizontal_scroll_tracking") == "aep_horizontal_scroll"
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_horizontal_scroll"]})
    fix = plan["fixes"][0]
    assert fix["trigger"] == "horizontalscroll"
    assert fix["web_interaction_name"] == SCROLL_PERCENT_TOKEN
    assert "Horizontal" in fix["rule_name"]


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
    # Hover gets its OWN eventType (not linkClicks) + web.webInteraction.type="other" so a healed
    # hover is distinguishable from a real click in AEP reporting (mirrors Adobe's pe=o link).
    assert fix["event_type"] == "web.webinteraction.hover"
    assert fix["web_interaction_type"] == "other"
    assert fix["xdm_path"] == "web.webInteraction.linkClicks"


def test_cdp_hover_dropdown_partial_metadata_is_deployable():
    """CDP hover rows often have selector without section/product — must not 400.

    Regression: incomplete scoped metadata skipped the row with
    'missing element context or no matching recipe'.
    """
    sid = "cdp_aep_websdk_hover_dropdown_1"
    # Selector + label → scoped hover fix
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": [sid],
            "heal_rows": [
                {
                    "scenario_id": sid,
                    "interaction_filter_key": "hover_dropdown",
                    "element_metadata": {
                        "selector": "[aria-haspopup]",
                        "text": "Services",
                    },
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 1
    assert plan["fixes"][0]["recipe_id"] == "aep_hover_tracking"
    assert plan["fixes"][0]["trigger"] == "mouseover"
    assert plan["fixes"][0].get("element_selector") == "[aria-haspopup]"

    # Selector only (no label) → grouped fallback, still deployable
    plan2 = build_aep_heal_plan(
        {},
        {
            "scenario_ids": [sid],
            "heal_rows": [
                {
                    "scenario_id": sid,
                    "interaction_filter_key": "hover_dropdown",
                    "element_metadata": {"selector": "div.menu"},
                }
            ],
        },
    )
    assert plan2["skipped_scenarios"] == []
    assert len(plan2["fixes"]) == 1
    assert plan2["fixes"][0]["recipe_id"] == "aep_hover_tracking"
    assert plan2["fixes"][0].get("rule_name") == "AEP Heal - Hover sendEvent"


def test_form_start_recipe_closed_gap():
    # Was deferred (Core has no focus event); now heals via a click-on-form-field approximation.
    assert "aep_form_start_tracking" in AEP_HEAL_RECIPES
    assert aep_scenario_is_healable("aep_form_start_tracking")
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_form_start_tracking"]})
    fix = plan["fixes"][0]
    assert fix["scenario_id"] == "aep_form_start_tracking"
    assert fix["trigger"] == "focus"
    assert fix["event_type"] == "web.webinteraction.formStart"
    assert fix["xdm_path"] == "web.webInteraction.linkClicks"


def test_non_click_interactions_carry_distinct_web_interaction_type():
    # Form/scroll/search/hover ride the linkClicks metric but must stay separable from real clicks:
    # each carries web.webInteraction.type="other" (the XDM analog of Adobe's pe=o "other" link).
    for scenario in (
        "aep_form_submit_classified", "aep_form_start_tracking", "aep_scroll_depth",
        "aep_hover_tracking",
        "aep_form_field_error_tracking", "aep_form_load_tracking", "aep_form_abandon_tracking",
    ):
        plan = build_aep_heal_plan({}, {"scenario_ids": [scenario]})
        assert plan["fixes"][0]["web_interaction_type"] == "other"


def test_search_recipe_uses_standard_xdm_shape():
    # Reshaped off the non-standard siteSearch.term/`search` to a valid webInteraction shape.
    recipe = AEP_HEAL_RECIPES["aep_internal_search_classified"]
    assert recipe["xdm_path"] == "web.webInteraction.linkClicks"
    assert recipe["event_type"] == "web.webinteraction.internalSearch"


def test_new_form_phases_present_and_healable():
    from core.heal.aep.plan import resolve_aep_recipe

    for rid in ("aep_form_field_error_tracking", "aep_form_load_tracking", "aep_form_abandon_tracking"):
        assert rid in AEP_HEAL_RECIPES
        assert aep_scenario_is_healable(rid)
    # Phase variant labels route via keyword (not just exact id) — NOT to the generic form-submit.
    assert resolve_aep_recipe("aep_form_load_impression") == "aep_form_load_tracking"
    assert resolve_aep_recipe("some_field_error_probe") == "aep_form_field_error_tracking"


@pytest.mark.parametrize(
    "detected_id,expected_recipe,expected_trigger",
    [
        ("dropdown_menu_tracking", "aep_dropdown_tracking", "dropdown"),
        ("location_interaction_tracking", "aep_location_tracking", "location"),
    ],
)
def test_dropdown_location_gaps_closed(detected_id, expected_recipe, expected_trigger):
    # Dedicated recipes (NOT the generic click recipe): distinct recipe_ids + triggers whose
    # selectors actually match the controls the probes detect (see test_websdk_rule_trigger).
    assert aep_scenario_is_healable(detected_id)
    plan = build_aep_heal_plan({}, {"scenario_ids": [detected_id]})
    assert plan["skipped_scenarios"] == []
    fix = plan["fixes"][0]
    assert fix["scenario_id"] == detected_id          # detected label preserved
    assert fix["recipe_id"] == expected_recipe        # dedicated recipe, not aep_button_click_tracking
    assert fix["trigger"] == expected_trigger


def test_dropdown_location_not_deduped_with_click():
    # Regression: dropdown + location must NOT collapse into the generic click recipe when a click
    # is also selected — three distinct recipe_ids -> three fixes (the old alias-to-click would drop
    # two of them to the seen_recipes dedup).
    plan = build_aep_heal_plan(
        {},
        {"scenario_ids": [
            "aep_click_tracking_classified",   # -> aep_button_click_tracking
            "dropdown_menu_tracking",          # -> aep_dropdown_tracking
            "location_interaction_tracking",   # -> aep_location_tracking
        ]},
    )
    assert len(plan["fixes"]) == 3
    assert {f["recipe_id"] for f in plan["fixes"]} == {
        "aep_button_click_tracking",
        "aep_dropdown_tracking",
        "aep_location_tracking",
    }
    assert plan["skipped_scenarios"] == []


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
    from core.heal.aep.plan import resolve_aep_recipe

    assert resolve_aep_recipe("aep_button_click_tracking") == "aep_button_click_tracking"      # exact
    assert resolve_aep_recipe("aep_click_tracking_classified") == "aep_button_click_tracking"  # alias
    assert resolve_aep_recipe("aep_form_interaction_tracking") == "aep_form_submit_classified" # alias
    assert resolve_aep_recipe("aep_some_new_scroll_variant") == "aep_scroll_depth"             # keyword
    # closed gaps: form-start heals (exact); dropdown / location now have DEDICATED recipes
    assert resolve_aep_recipe("aep_form_start_tracking") == "aep_form_start_tracking"
    assert resolve_aep_recipe("dropdown_menu_tracking") == "aep_dropdown_tracking"
    assert resolve_aep_recipe("location_interaction_tracking") == "aep_location_tracking"
    # infrastructure / empty -> still no recipe
    assert resolve_aep_recipe("aep_alloy_launch") is None
    assert resolve_aep_recipe("aep_config_id") is None
    assert resolve_aep_recipe("aep_tracking_stability") is None
    assert resolve_aep_recipe("") is None


def test_resolve_cdp_aep_websdk_page_load_scenario():
    """Nodriver CDP emits ``cdp_aep_websdk_page_load`` — must map to page-view recipe.

    Regression: keyword table only had page_view*, so Auto Heal skipped the row with
    'missing element context or no matching recipe'.
    """
    from core.heal.aep.plan import resolve_aep_recipe, stamp_heal_supported

    assert resolve_aep_recipe("cdp_aep_websdk_page_load") == "aep_page_view"
    assert resolve_aep_recipe(
        "cdp_aep_websdk_unknown_signal",
        interaction_filter_key="page_load",
    ) == "aep_page_view"
    assert resolve_aep_recipe("cdp_aep_websdk_button_click_2") == "aep_button_click_tracking"
    assert resolve_aep_recipe("cdp_aep_websdk_scroll") == "aep_scroll_depth"

    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["cdp_aep_websdk_page_load"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_aep_websdk_page_load",
                    "interaction_filter_key": "page_load",
                    "scenario_title": "AEP Web SDK Page Load",
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 1
    assert plan["fixes"][0]["scenario_id"] == "cdp_aep_websdk_page_load"
    assert plan["fixes"][0]["recipe_id"] == "aep_page_view"
    assert plan["fixes"][0]["trigger"] == "pageload"

    stamped = stamp_heal_supported(
        [
            {
                "scenario_id": "cdp_aep_websdk_page_load",
                "interaction_filter_key": "page_load",
                "status": "FAIL",
            }
        ]
    )
    assert stamped[0]["heal_supported"] is True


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


# ---------------------------------------------------------------------------
# heal_supported stamping (2026-07-07) — the results UI hides "Auto Heal Now"
# on rows stamped False (infrastructure findings with no fix recipe; the 404
# row offered the button live and it could only error).
# ---------------------------------------------------------------------------


def test_stamp_heal_supported_flags_each_row():
    from core.heal.aep.plan import stamp_heal_supported

    scenarios = [
        {"scenario_id": "aep_page_view", "status": "FAIL"},          # recipe exists
        {
            "scenario_id": "dropdown_menu_tracking",
            "status": "FAIL",
            "element_metadata": {
                "control_label": "Products",
                "selector": ".nav-dropdown-toggle",
                "section_heading": "Navigation",
            },
        },
        {"scenario_id": "aep_form_submit_1", "status": "FAIL"},      # keyword -> form submit
        {
            "scenario_id": "aep_cta_12",
            "status": "FAIL",
            "element_metadata": {
                "control_label": "Apply Now",
                "selector": "#apply",
                "section_heading": "Hero",
            },
        },
        {"scenario_id": "page404_error_tagging", "status": "FAIL"},  # infrastructure: no recipe
        {"scenario_id": "404_tracking", "status": "FAIL"},           # infrastructure: no recipe
        {"scenario_id": "aep_alloy_launch", "status": "PASS"},       # infrastructure: no recipe
        {"scenario_id": "aep_config_id", "status": "PASS"},          # infrastructure: no recipe
    ]
    out = stamp_heal_supported(scenarios)

    by_sid = {s["scenario_id"]: s["heal_supported"] for s in out}
    assert by_sid["aep_page_view"] is True
    assert by_sid["dropdown_menu_tracking"] is True
    assert by_sid["aep_form_submit_1"] is True
    assert by_sid["aep_cta_12"] is True
    assert by_sid["page404_error_tagging"] is False
    assert by_sid["404_tracking"] is False
    assert by_sid["aep_alloy_launch"] is False
    assert by_sid["aep_config_id"] is False


def test_stamp_heal_supported_click_family_requires_section():
    from core.heal.aep.plan import stamp_heal_supported

    scenarios = [
        {
            "scenario_id": "aep_cta_1",
            "element_metadata": {"control_label": "Apply", "selector": "#apply"},
        },
    ]
    out = stamp_heal_supported(scenarios)
    assert out[0]["heal_supported"] is False


def test_stamp_heal_supported_preserves_existing_flag_and_tolerates_junk():
    from core.heal.aep.plan import stamp_heal_supported

    scenarios = [
        {"scenario_id": "aep_page_view", "heal_supported": False},  # pre-set flag wins
        {"no_scenario_id": True},                                    # no id -> not healable
        "not-a-dict",                                                # tolerated, untouched
    ]
    out = stamp_heal_supported(scenarios)
    assert out[0]["heal_supported"] is False
    assert out[1]["heal_supported"] is False
    assert out[2] == "not-a-dict"


def test_internal_search_tracking_resolves_to_search_recipe():
    from core.heal.aep.plan import resolve_aep_recipe

    assert resolve_aep_recipe("internal_search_tracking") == "aep_internal_search_classified"


def test_search_heal_fans_out_scoped_form_submit_rule():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["internal_search_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "internal_search_tracking",
                    "interaction_filter_key": "search",
                    "element_metadata": {
                        "selector": "#siteSearchForm",
                        "submit_selector": "#siteSearchForm",
                        "input_selector": "#siteSearchForm input[type='search']",
                        "control_label": "Site search",
                        "search_trigger": "submit",
                    },
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["recipe_id"] == "aep_internal_search_classified"
    assert fix["trigger"] == "submit"
    assert fix["element_selector"] == "#siteSearchForm"
    assert fix["event_type"] == "web.webinteraction.internalSearch"
    assert fix["rule_name"].startswith("AEP Heal - Search: Site search [")


def test_search_heal_fans_out_scoped_enter_key_rule_without_form():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["internal_search_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "internal_search_tracking",
                    "interaction_filter_key": "search",
                    "element_metadata": {
                        "selector": "input[name='q']",
                        "input_selector": "input[name='q']",
                        "control_label": "Search loans",
                        "search_trigger": "searchsubmit",
                    },
                }
            ],
        },
    )
    fix = plan["fixes"][0]
    assert fix["trigger"] == "searchsubmit"
    assert fix["element_selector"] == "input[name='q']"
    assert fix["rule_name"].startswith("AEP Heal - Search: Search loans [")


def test_cdp_search_row_with_selector_only_is_deployable():
    """Nodriver CDP stamps selector+label without search_trigger — must still heal."""
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["cdp_aep_websdk_search_1"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_aep_websdk_search_1",
                    "interaction_filter_key": "search",
                    "scenario_title": "AEP Web SDK Search - Search",
                    "element_metadata": {
                        "selector": "input[type='search']",
                        "tag": "input",
                        "control_label": "Search",
                        "engine": "nodriver_cdp",
                        "selector_source": "cdp_stamp",
                    },
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["recipe_id"] == "aep_internal_search_classified"
    assert fix["trigger"] == "searchsubmit"
    assert fix["element_selector"] == "input[type='search']"
    assert "AEP Heal - Search:" in fix["rule_name"]


def test_cdp_search_row_replaces_audit_stamp_selector_before_deploy():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["cdp_aep_websdk_search_1"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_aep_websdk_search_1",
                    "interaction_filter_key": "search",
                    "scenario_title": "AEP Web SDK Search - Search",
                    "element_metadata": {
                        "selector": '[data-cdp-audit-btn="search:1"]',
                        "tag": "input",
                        "input_type": "search",
                        "placeholder": "Search here",
                        "control_label": "Search",
                        "engine": "nodriver_cdp",
                        "selector_source": "cdp_stamp",
                    },
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    fix = plan["fixes"][0]
    assert fix["trigger"] == "searchsubmit"
    assert fix["element_selector"] == 'input[placeholder="Search here"]'
    assert '[data-cdp-audit-btn="' not in fix["element_selector"]


def test_cdp_dropdown_row_never_deploys_audit_stamp_selector():
    """Regression: xerabankaep Products click had no alloy call (2026-08-10).

    Heal published ``AEP Heal - Dropdown: Toggle menu`` scoped to
    ``[data-cdp-audit-btn="dropdown:1"]`` — an audit-only stamp missing on the
    live DOM. Live Products clicks never matched; proof could still pass while
    the stamp existed in the probe session.
    """
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["cdp_aep_websdk_dropdown_1"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_aep_websdk_dropdown_1",
                    "interaction_filter_key": "dropdown",
                    "scenario_title": "AEP Web SDK Dropdown - Toggle menu",
                    "element_metadata": {
                        "selector": '[data-cdp-audit-btn="dropdown:1"]',
                        "tag": "a",
                        "control_label": "Toggle menu",
                        "section_heading": "Toggle menu",
                        "engine": "nodriver_cdp",
                        "selector_source": "cdp_stamp",
                    },
                }
            ],
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["recipe_id"] == "aep_dropdown_tracking"
    assert fix["trigger"] == "dropdown"
    assert '[data-cdp-audit-btn="' not in str(fix.get("element_selector") or "")
    selector = str(fix.get("element_selector") or "")
    assert selector
    assert "dropdown-toggle" in selector or "aria-haspopup" in selector or "aria-expanded" in selector


def test_search_heal_never_deploys_grouped_all_forms_fallback():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["internal_search_tracking"]})
    assert plan["fixes"] == []
    assert plan["skipped_scenarios"] == ["internal_search_tracking"]
    assert "aep_internal_search_classified" not in {f.get("recipe_id") for f in plan["fixes"]}


def test_popup_tracking_resolves_to_popup_recipe():
    from core.heal.aep.plan import resolve_aep_recipe

    assert resolve_aep_recipe("popup_tracking") == "aep_popup_tracking"


def test_popup_heal_fans_out_scoped_rules_per_apply_now():
    heal_rows = [
        {
            "scenario_id": "popup_tracking",
            "interaction_filter_key": "popup",
            "element_metadata": {
                "selector": "button[data-product='savings']",
                "control_label": "Apply Now",
                "section_heading": "Savings Account",
            },
        },
        {
            "scenario_id": "popup_tracking",
            "interaction_filter_key": "popup",
            "element_metadata": {
                "selector": "button[data-product='home-loan']",
                "control_label": "Apply Now",
                "section_heading": "Home Loan",
            },
        },
    ]
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["popup_tracking"],
            "heal_rows": heal_rows,
        },
    )
    assert plan["skipped_scenarios"] == []
    assert len(plan["fixes"]) == 2
    triggers = {fix["trigger"] for fix in plan["fixes"]}
    assert triggers == {"popupclick"}
    selectors = {fix["element_selector"] for fix in plan["fixes"]}
    assert selectors == {
        "button[data-product='savings']",
        "button[data-product='home-loan']",
    }
    names = {fix["rule_name"] for fix in plan["fixes"]}
    assert len(names) == 2
    assert all(name.startswith("AEP Heal - Pop up:") for name in names)
    # Distinct Edge payloads: section baked into webInteraction.name + unique XDM DEs
    interaction_names = {fix["web_interaction_name"] for fix in plan["fixes"]}
    assert interaction_names == {"Apply Now | Savings Account", "Apply Now | Home Loan"}
    de_names = {fix["data_element_name"] for fix in plan["fixes"]}
    assert len(de_names) == 2
    assert all(name.startswith("AEP Heal - Pop up XDM:") for name in de_names)
    assert all("[" in name and "]" in name for name in de_names)


def test_button_click_scoped_link_clicks_bakes_section_into_name():
    """Any scoped linkClicks heal (not only popups) must stamp Button | section."""
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["button_click_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "button_click_tracking",
                    "interaction_filter_key": "button_click",
                    "element_metadata": {
                        "selector": "button.view-profile[data-leader-id='arun']",
                        "control_label": "View Profile",
                        "section_heading": "Arun Mehta",
                    },
                }
            ],
        },
    )
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert "linkClicks" in fix["event_type"] or "linkClicks" in fix["xdm_path"]
    assert fix["web_interaction_name"] == "View Profile | Arun Mehta"
    assert "View Profile | Arun Mehta" in fix["data_element_name"]


def test_popup_heal_uses_product_when_section_missing():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["popup_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "popup_tracking",
                    "interaction_filter_key": "popup",
                    "element_metadata": {
                        "selector": "button[data-product='savings']",
                        "control_label": "Apply Now",
                        "product": "savings",
                    },
                }
            ],
        },
    )
    assert len(plan["fixes"]) == 1
    fix = plan["fixes"][0]
    assert fix["web_interaction_name"] == "Apply Now | Savings"
    assert fix["data_element_name"].startswith("AEP Heal - Pop up XDM:")
    assert "Apply Now | Savings" in fix["data_element_name"]


def test_stamp_heal_supported_popup_tracking_requires_section_or_product():
    from core.heal.aep.plan import stamp_heal_supported

    ready = stamp_heal_supported(
        [
            {
                "scenario_id": "popup_tracking",
                "element_metadata": {
                    "control_label": "Apply Now",
                    "selector": "button[data-product='savings']",
                    "section_heading": "Savings Account",
                },
            }
        ]
    )
    assert ready[0]["heal_supported"] is True

    ready_via_product = stamp_heal_supported(
        [
            {
                "scenario_id": "popup_tracking",
                "element_metadata": {
                    "control_label": "Apply Now",
                    "selector": "button[data-product='savings']",
                    "product": "savings",
                },
            }
        ]
    )
    assert ready_via_product[0]["heal_supported"] is True

    missing_context = stamp_heal_supported(
        [
            {
                "scenario_id": "popup_tracking",
                "element_metadata": {
                    "control_label": "Apply Now",
                    "selector": "button[data-product='savings']",
                },
            }
        ]
    )
    assert missing_context[0]["heal_supported"] is False

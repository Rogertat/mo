"""statusMessage recipe family (WBS 9.1) — Error messages + Success messages.

The two hard design constraints these tests pin down:

* The XDM payload must count as interaction XDM (push_is_xdm_interaction) but must NEVER
  satisfy the click contract (has_web_interaction_link_click) — a statusMessage beacon riding
  the linkClicks metric would false-PASS click contracts whenever a click surfaces a message.
* PII guard: the payload is built from deploy-time constants only (eventType + type/name);
  no message text is ever captured.
"""

import json

import pytest

from core.heal.aep.plan import (
    AEP_HEAL_RECIPES,
    aep_fix_action_payload,
    aep_scenario_is_healable,
    build_aep_heal_plan,
    resolve_aep_recipe,
)
from core.platform.aep_websdk.rules import (
    CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    build_xdm_data_element_payload,
    default_event_settings,
    event_delegate_for_trigger,
)
from util.aep_xdm_utils import has_web_interaction_link_click, push_is_xdm_interaction

ERROR_RECIPE = "aep_error_message_tracking"
SUCCESS_RECIPE = "aep_success_message_tracking"


@pytest.mark.parametrize(
    "recipe_id, event_type, name",
    [
        (ERROR_RECIPE, "web.statusMessage.error", "Error message"),
        (SUCCESS_RECIPE, "web.statusMessage.success", "Success message"),
    ],
)
def test_recipe_shapes(recipe_id, event_type, name):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    assert recipe["event_type"] == event_type
    assert recipe["web_interaction_type"] == "other"
    assert recipe["web_interaction_name"] == name
    # No metric slot on purpose — see the module docstring / plan.py comment.
    assert recipe["xdm_path"] == ""
    assert recipe["data_element_name"]
    assert recipe["rule_name"].startswith("AEP Heal - ")


@pytest.mark.parametrize("trigger", ["errormessage", "successmessage"])
def test_triggers_resolve_to_enters_viewport(trigger):
    assert event_delegate_for_trigger(trigger) == CORE_ENTERS_VIEWPORT_EVENT_DELEGATE
    settings = default_event_settings(trigger)
    assert settings["frequency"] == "firstEntry"  # impression flood guard
    assert settings["elementSelector"]


def test_error_selector_targets_alert_surfaces():
    selector = default_event_settings("errormessage")["elementSelector"]
    assert '[role="alert"]' in selector
    assert ".error-message" in selector
    # Errors must not depend on role="status" (that's the loading/success live region).
    assert '[role="status"]' not in selector


def test_success_selector_and_spinner_doorman():
    selector = default_event_settings("successmessage")["elementSelector"]
    assert '[role="status"]' in selector
    assert ".success" in selector
    # [role="status"] also matches spinners/progress — the recipe must carry the doorman.
    doorman = AEP_HEAL_RECIPES[SUCCESS_RECIPE]["condition_source"]
    assert "aria-busy" in doorman
    assert "spinner" in doorman
    assert "return" in doorman
    # The error recipe needs no doorman (role="alert" is unambiguous).
    assert "condition_source" not in AEP_HEAL_RECIPES[ERROR_RECIPE]


def test_doorman_reads_no_element_text():
    doorman = AEP_HEAL_RECIPES[SUCCESS_RECIPE]["condition_source"]
    for accessor in ("textContent", "innerText", "innerHTML", ".value"):
        assert accessor not in doorman


@pytest.mark.parametrize(
    "scenario_id, expected",
    [
        (ERROR_RECIPE, ERROR_RECIPE),
        (SUCCESS_RECIPE, SUCCESS_RECIPE),
        ("error_message_display_tracking", ERROR_RECIPE),  # keyword variant
        ("aep_success_message_shown", SUCCESS_RECIPE),  # keyword variant
        ("form_error_message_tracking", ERROR_RECIPE),  # must beat the generic ("form",) rule
    ],
)
def test_scenario_resolution(scenario_id, expected):
    assert resolve_aep_recipe(scenario_id) == expected
    assert aep_scenario_is_healable(scenario_id)


@pytest.mark.parametrize(
    "filter_key, expected",
    [("error_messages", ERROR_RECIPE), ("success_messages", SUCCESS_RECIPE)],
)
def test_filter_key_bridge(filter_key, expected):
    payload = aep_fix_action_payload(filter_key, "missing_tracking")
    assert payload is not None
    assert payload["recipe_id"] == expected
    assert payload["fix_tier"] == "add_rule"


def test_build_plan_groups_both_recipes():
    plan = build_aep_heal_plan(None, {"scenario_ids": [ERROR_RECIPE, SUCCESS_RECIPE]})
    assert [f["recipe_id"] for f in plan["fixes"]] == [ERROR_RECIPE, SUCCESS_RECIPE]
    assert plan["skipped_scenarios"] == []


@pytest.mark.parametrize("recipe_id", [ERROR_RECIPE, SUCCESS_RECIPE])
def test_data_element_payload_has_no_link_click_metric(recipe_id):
    recipe = AEP_HEAL_RECIPES[recipe_id]
    payload = build_xdm_data_element_payload(
        recipe["data_element_name"],
        "EX123",
        recipe["xdm_path"],
        recipe["event_type"],
        web_interaction_type=recipe["web_interaction_type"],
        web_interaction_name=recipe["web_interaction_name"],
    )
    settings = json.loads(payload["data"]["attributes"]["settings"])
    data = settings["data"]
    assert data["eventType"] == recipe["event_type"]
    web_interaction = data["web"]["webInteraction"]
    assert web_interaction["type"] == "other"
    assert web_interaction["name"] == recipe["web_interaction_name"]
    assert "linkClicks" not in web_interaction  # click-contract isolation


@pytest.mark.parametrize("event_type", ["web.statusMessage.error", "web.statusMessage.success"])
def test_beacon_shape_counts_as_interaction_but_not_click(event_type):
    push = {
        "event": event_type,
        "web": {"webInteraction": {"type": "other", "name": "Error message"}},
    }
    assert push_is_xdm_interaction(push)
    assert not has_web_interaction_link_click([push])

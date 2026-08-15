"""Form FIELD-ERROR rows + the custom-code condition ("doorman") machinery (checklist item 4).

The change trigger fires on EVERY field edit; a doorman-less field-error rule would count
every normal visitor as an "error" (mistracked data by design — the product's own disease).
The rule therefore carries a core::conditions::custom-code component gating the action on
`!event.element.checkValidity()`. Payload shape verified 2026-07-05 against the live demo-org
Core package (conditions[].id + settings schema {source} with a function(event,target)
transform) AND Adobe's rule-components endpoint documentation.
"""

import asyncio
import json

from core.heal.aep.plan import AEP_HEAL_RECIPES, build_aep_heal_plan, resolve_aep_recipe
from core.audit.engines.aep import AepWebSdkAuditEngine
from core.platform.aep_websdk.tags_client import MockTagsClient
from core.platform.aep_websdk.rules import (
    CORE_CUSTOM_CODE_CONDITION_DELEGATE,
    build_rule_condition_component_payload,
)
from tests.test_aep_form_start_rows import _detection, _form_results


def _engine():
    return AepWebSdkAuditEngine(None)


# --------------------------------------------------------------------------- #
# Condition payload + recipe shape
# --------------------------------------------------------------------------- #

def test_condition_component_payload_shape():
    payload = build_rule_condition_component_payload(
        "RL1", "EXcore", "AEP Heal - Form Field Error: contactForm [abc] - condition",
        "return !!(event && event.element && !event.element.checkValidity());",
    )
    data = payload["data"]
    assert data["type"] == "rule_components"
    attrs = data["attributes"]
    assert attrs["delegate_descriptor_id"] == CORE_CUSTOM_CODE_CONDITION_DELEGATE == "core::conditions::custom-code"
    settings = json.loads(attrs["settings"])
    assert settings == {"source": "return !!(event && event.element && !event.element.checkValidity());"}
    assert data["relationships"]["rules"]["data"] == [{"id": "RL1", "type": "rules"}]
    assert data["relationships"]["extension"]["data"] == {"id": "EXcore", "type": "extensions"}


def test_field_error_recipe_carries_doorman_and_change_trigger():
    recipe = AEP_HEAL_RECIPES["aep_form_field_error_tracking"]
    assert recipe["trigger"] == "change"
    assert "checkValidity" in recipe["condition_source"]
    assert recipe["condition_source"].startswith("return ")


def test_per_form_field_error_id_resolves_to_field_error_recipe():
    assert resolve_aep_recipe("aep_form_field_error_2") == "aep_form_field_error_tracking"


def test_mock_tags_client_threads_condition_source():
    client = MockTagsClient()
    rule = asyncio.run(client.create_websdk_rule(
        "PR1", "AEP Heal - Form Field Error: contactForm [abc]",
        ["DE"], trigger="change", element_selector="#contactForm input",
        condition_source="return true;",
    ))
    assert rule["condition_source"] == "return true;"
    assert rule["condition_component_id"].startswith("CC")
    # No condition requested -> no condition component id.
    bare = asyncio.run(client.create_websdk_rule("PR1", "r2", ["DE"]))
    assert bare["condition_component_id"] == ""


# --------------------------------------------------------------------------- #
# Per-form FIELD-ERROR row emission
# --------------------------------------------------------------------------- #

def test_per_form_field_error_rows_emitted_fail_with_selectors():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(), None
    )
    rows = {s["scenario_id"]: s for s in scenarios}
    for i in (1, 2, 3):
        row = rows[f"aep_form_field_error_{i}"]
        assert row["status"] == "FAIL"
        assert row["interaction_filter_key"] == "form"
        assert row["element_metadata"]["selector"]


def test_per_form_field_error_rows_pass_when_error_events_seen():
    detection = _detection()
    detection["ee_classification_counts"] = {"form_error": 2}
    scenarios = _engine()._generate_aep_scenario_results(
        detection, None, _form_results(), None
    )
    rows = [s for s in scenarios if s["scenario_id"].startswith("aep_form_field_error_")]
    assert len(rows) == 3
    assert all(s["status"] == "PASS" for s in rows)


def test_no_addresses_no_field_error_rows():
    scenarios = _engine()._generate_aep_scenario_results(
        _detection(), None, _form_results(with_addresses=False), None
    )
    assert not any(s["scenario_id"].startswith("aep_form_field_error_") for s in scenarios)


# --------------------------------------------------------------------------- #
# Heal plan fan-out: condition + fields-inside-form scoping ride into the fix
# --------------------------------------------------------------------------- #

def test_plan_fans_out_field_error_rules_with_doorman():
    ctx = {
        "scenario_ids": ["aep_form_field_error_1", "aep_form_field_error_2"],
        "heal_rows": [
            {"scenario_id": "aep_form_field_error_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_field_error_2",
             "element_metadata": {"selector": "#branchSearchForm", "control_label": "branchSearchForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    fixes = plan["fixes"]
    assert len(fixes) == 2
    assert all(f["trigger"] == "change" for f in fixes)
    assert all("checkValidity" in f["condition_source"] for f in fixes)
    assert fixes[0]["rule_name"].startswith("AEP Heal - Form Field Error: contactForm [")
    assert fixes[0]["element_selector"] == (
        "#contactForm input, #contactForm textarea, #contactForm select"
    )


def test_same_form_start_and_field_error_are_two_switches():
    ctx = {
        "scenario_ids": ["aep_form_start_1", "aep_form_field_error_1"],
        "heal_rows": [
            {"scenario_id": "aep_form_start_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
            {"scenario_id": "aep_form_field_error_1",
             "element_metadata": {"selector": "#contactForm", "control_label": "contactForm"}},
        ],
    }
    plan = build_aep_heal_plan({}, ctx)
    kinds = sorted(f["rule_name"].split(":")[0] for f in plan["fixes"])
    assert len(plan["fixes"]) == 2
    assert kinds == ["AEP Heal - Form Field Error", "AEP Heal - Form Start"]

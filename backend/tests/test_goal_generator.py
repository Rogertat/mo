"""Tests for blueprint-generated Define Goals from tracking contracts."""

from core.heal.launch.core.metrics_matcher import heal_row_matches_metric, list_metric_specs_from_goals
from core.heal.launch.core.deploy_plan import validate_heal_deploy_project_data
from core.contract.goal_generator import (
    SOURCE_BLUEPRINT_GENERATED,
    dedupe_contracts,
    generate_from_contract_dicts,
    generate_goal_tree_from_contracts,
)
from core.contract.blueprint.defaults import default_tracking_blueprint_rows
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.generator import generate_contract_from_blueprint


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _phone_contract():
    rows = {
        row["interaction_filter_key"]: row
        for row in default_tracking_blueprint_rows()
        if row["platform"] == "adobe_launch"
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows["click_phone"]))
    return generate_contract_from_blueprint(
        blueprint,
        {"text": "Call Us", "href": "tel:+18005551212"},
        discovery_id="discovery-phone-1",
    )


def test_generate_metric_from_phone_contract():
    contract = _phone_contract()
    result = generate_from_contract_dicts([contract.to_api_dict()])
    assert result["metric_count"] == 1
    metric = result["metrics"][0]
    assert metric["metric_name"] == "Click to Phone"
    assert metric["events"][0]["datalayer_event_name"] == ""
    assert metric["events"][0]["event_trigger_type"] == "Click"
    assert metric["metadata"]["source"] == SOURCE_BLUEPRINT_GENERATED
    assert metric["metadata"]["interaction_filter_key"] == "click_phone"
    assert metric["dimensions"][0]["dimension_id"] < 0
    assert metric["dimensions"][0]["evars"][0]["evar_id"] < 0


def test_generated_goals_validate_complete_details_schema():
    """Blueprint goals must include dimension_id and evar_id for complete-details save."""
    from models import ProjectCompleteDetailsCreate

    contract = _phone_contract()
    goals = generate_goal_tree_from_contracts([contract])
    payload = ProjectCompleteDetailsCreate(
        project_title="Heal Test",
        goals=goals,
    )
    kpi = payload.goals[0].kpi_categories[0].kpis[0]
    assert kpi.dimensions[0].dimension_id < 0
    assert kpi.dimensions[0].evars[0].evar_id < 0


def test_dedupe_same_subtype_contracts():
    contract = _phone_contract()
    deduped = dedupe_contracts([contract, contract, contract])
    assert len(deduped) == 1


def test_dedupe_keeps_sibling_contracts_with_distinct_discovery_ids():
    first = _phone_contract()
    second = _phone_contract()
    second.discovery_id = "discovery-phone-2"
    second.scenario_id = "cta_interaction_second"
    deduped = dedupe_contracts([first, second])
    assert len(deduped) == 2
    result = generate_from_contract_dicts(
        [first.to_api_dict(), second.to_api_dict()],
        dedupe=True,
    )
    assert result["metric_count"] == 2
    assert result["metrics"][0]["metric_id"] != result["metrics"][1]["metric_id"]


def test_generated_goals_match_click_to_phone_row():
    contract = _phone_contract()
    goals = generate_goal_tree_from_contracts([contract])
    specs = list_metric_specs_from_goals(goals)
    assert len(specs) == 1
    assert heal_row_matches_metric(
        specs[0],
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
        },
    )


def test_generate_gtm_metric_push_target():
    from core.contract.blueprint.defaults import default_tracking_blueprint_rows
    from core.contract.goal_generator_from_observed import infer_contract_from_push

    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows[("gtm", "click_phone")]))
    contract = generate_contract_from_blueprint(
        blueprint,
        {"text": "Call Us", "href": "tel:+18005551212"},
    )
    result = generate_from_contract_dicts([contract.to_api_dict()])
    assert result["metrics"][0]["metadata"]["push_target"] == "dataLayer"
    assert result["metrics"][0]["events"][0]["datalayer_event_name"] == ""
    # Heal deploy validation requires a real site event name on the contract.
    site_contract = infer_contract_from_push(
        {
            "event": "clickInteraction",
            "clickInteraction": {"label": "Call Us", "category": "Click to phone"},
        },
        interaction_filter_key="click_phone",
        scenario_id="click_to_phone_tracking",
        platform="adobe_launch",
        prefer_observed_event=True,
    )
    goals = generate_goal_tree_from_contracts([site_contract])
    message = validate_heal_deploy_project_data(
        {"goals": goals},
        heal_context={
            "scenario_ids": ["click_to_phone_tracking"],
            "requires_tracking_rules": True,
        },
    )
    assert message is None


def test_generate_form_and_scroll_contracts():
    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    form_blueprint = TrackingBlueprint.from_row(_Row(rows[("adobe_launch", "form")]))
    scroll_blueprint = TrackingBlueprint.from_row(_Row(rows[("gtm", "scroll")]))
    form_contract = generate_contract_from_blueprint(
        form_blueprint,
        {"text": "Contact Form", "form_name": "Contact Form"},
    )
    scroll_contract = generate_contract_from_blueprint(
        scroll_blueprint,
        {"text": "<Scroll Percent>", "control_label": "Scroll depth"},
    )
    form_result = generate_from_contract_dicts([form_contract.to_api_dict()])
    scroll_result = generate_from_contract_dicts([scroll_contract.to_api_dict()])
    assert form_result["metrics"][0]["events"][0]["datalayer_event_name"] == ""
    assert scroll_result["metrics"][0]["events"][0]["datalayer_event_name"] == ""
    assert scroll_result["metrics"][0]["metadata"]["push_target"] == "dataLayer"


def test_hover_dropdown_contract_generates_hover_trigger_not_click():
    """Regression: mouseover hover contracts must not collapse to Click.

    That bug made Launch heal extract a Click rule, then filter it out for
    hover/mouseover selection → "No Adobe Launch tracking rules could be generated".
    """
    from core.heal.launch.core.deploy_plan import filter_rules_for_heal_selection

    result = generate_from_contract_dicts(
        [
            {
                "interaction_filter_key": "hover_dropdown",
                "platform": "adobe_launch",
                "datalayer_event_name": "hoverDropdown",
                "datalayer_root": "hover",
                "event_trigger_type": "mouseover",
                "beacon_type": "link",
                "required_field_paths": ["hover.element"],
                "dimension_mappings": [
                    {"name": "Hover Element", "data_layer_path": "hover.element"}
                ],
                "scenario_id": "cdp_launch_hover_dropdown_1",
                "coarse_interaction": "Hover",
                "issue_types": ["Hover"],
            }
        ]
    )
    assert result["metric_count"] == 1
    event = result["metrics"][0]["events"][0]
    assert event["event_trigger_type"] == "Hover"
    assert event["datalayer_event_name"] == "hoverDropdown"

    kept = filter_rules_for_heal_selection(
        [
            {
                "rule_name": "Hover Dropdown",
                "trigger_type": event["event_trigger_type"],
                "event_name": event["datalayer_event_name"],
            }
        ],
        {
            "scenario_ids": ["cdp_launch_hover_dropdown_1"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_launch_hover_dropdown_1",
                    "interaction_filter_key": "hover_dropdown",
                    "category": "Hover",
                }
            ],
        },
    )
    assert len(kept) == 1

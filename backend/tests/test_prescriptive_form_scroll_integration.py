"""Integration tests for form/scroll prescriptive enrich + heal contract flow."""

from services.launch_auto_heal.core.deploy_plan import validate_heal_deploy_project_data
from services.goal_generator import generate_from_contract_dicts
from services.interaction_probes.prescriptive_probe import (
    enrich_form_scenario_prescriptive,
    enrich_scroll_scenario_prescriptive,
)
from services.tracking_contract_comparator import GAP_MISSING_TRACKING


def test_form_prescriptive_enrich_produces_healable_contract():
    scenario = {
        "scenario_id": "form_tracking_1_formStart",
        "scenario_title": "Form 1 - Formstart",
        "status": "FAIL",
        "evidence": [],
        "details": "No form start",
        "recommendation": "Add tracking",
    }
    enriched = enrich_form_scenario_prescriptive(
        scenario,
        form_index=1,
        phase="formStart",
        hits=[],
        platform="adobe_launch",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["gap_code"] == GAP_MISSING_TRACKING
    assert enriched.get("expected_contract") is not None

    goals = generate_from_contract_dicts([enriched["expected_contract"]])["goals"]
    message = validate_heal_deploy_project_data(
        {"goals": goals},
        heal_context={
            "scenario_ids": ["form_tracking_1_formStart"],
            "requires_tracking_rules": True,
        },
    )
    assert message is None


def test_scroll_prescriptive_enrich_gtm_contract():
    scenario = {
        "scenario_id": "scroll_depth_tracking",
        "scenario_title": "Scroll Depth Tracking",
        "status": "FAIL",
        "evidence": [],
        "details": "No scroll",
        "recommendation": "Fix scroll",
    }
    enriched = enrich_scroll_scenario_prescriptive(
        scenario,
        scroll_events=[
            {
                "type": "GA4",
                "url": "https://www.google-analytics.com/g/collect?en=scroll",
                "post_data": "",
                "event_name": "scroll",
                "percent": "50",
                "is_scroll_event": True,
            }
        ],
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "scroll"
    assert enriched.get("expected_contract") is not None
    assert enriched["expected_contract"]["datalayer_event_name"] == "scroll"

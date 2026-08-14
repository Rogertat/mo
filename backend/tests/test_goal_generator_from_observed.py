"""Tests for observed data layer goal generation."""

from core.contract.goal_generator_from_observed import (
    SOURCE_OBSERVED_DATALAYER,
    generate_from_observed_heal_rows,
    heal_rows_have_observed_pushes,
    infer_contract_from_push,
)
from core.contract.payload_path_resolver import extract_leaf_paths, infer_datalayer_root


def test_extract_leaf_paths_nested_event_info():
    push = {
        "event": "internalcampaignClick",
        "eventInfo": {
            "eventLabel": "Apply Now",
            "placement": "hero",
        },
    }
    paths = extract_leaf_paths(push)
    assert "eventInfo.eventLabel" in paths
    assert "eventInfo.placement" in paths
    assert "event" not in paths


def test_infer_datalayer_root_from_nested_push():
    push = {
        "event": "formStart",
        "form": {"name": "Contact", "category": "Lead"},
    }
    paths = extract_leaf_paths(push)
    assert infer_datalayer_root(paths, push) == "form"


def test_infer_contract_from_observed_cta_push():
    push = {
        "event": "internalcampaignClick",
        "eventInfo": {"eventLabel": "Call Us", "placement": "header"},
    }
    contract = infer_contract_from_push(
        push,
        interaction_filter_key="cta",
        scenario_id="button_tracking_summary",
    )
    assert contract is not None
    assert contract.datalayer_event_name == "internalcampaignClick"
    assert contract.datalayer_root == "eventInfo"
    assert "eventInfo.eventLabel" in contract.required_field_paths


def test_prefer_observed_event_over_expected():
    push = {"event": "internalcampaignClick", "eventInfo": {"eventLabel": "CTA"}}
    contract = infer_contract_from_push(
        push,
        interaction_filter_key="cta",
        expected_event_name="ctaClick",
        prefer_observed_event=True,
    )
    assert contract is not None
    assert contract.datalayer_event_name == "internalcampaignClick"


def test_generate_from_observed_heal_rows():
    heal_rows = [
        {
            "scenario_id": "form_tracking_1_formStart",
            "category": "Form & Engagement Tracking Audit",
            "interaction_filter_key": "form",
            "gap_code": "missing_datalayer",
            "observed_contract": {
                "datalayer_pushes": [
                    {
                        "event": "formStart",
                        "form": {"name": "Contact Us", "category": "Lead Gen"},
                    }
                ],
            },
        }
    ]
    assert heal_rows_have_observed_pushes(heal_rows) is True
    result = generate_from_observed_heal_rows(heal_rows)
    assert result["metric_count"] == 1
    assert result["source"] == SOURCE_OBSERVED_DATALAYER
    metric = result["metrics"][0]
    assert metric["events"][0]["datalayer_event_name"] == "formStart"
    assert metric["metadata"]["source"] == SOURCE_OBSERVED_DATALAYER


def test_generate_empty_when_no_observed_pushes():
    result = generate_from_observed_heal_rows(
        [{"scenario_id": "form_tracking_1_formStart", "gap_code": "missing_datalayer"}]
    )
    assert result["metric_count"] == 0
    assert heal_rows_have_observed_pushes([]) is False

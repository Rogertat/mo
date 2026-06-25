"""Tests for prescriptive field persistence helpers."""

from services.prescriptive_audit_fields import (
    enrich_scenario_api_dict,
    merge_prescriptive_element_metadata,
)


def test_merge_prescriptive_element_metadata():
    merged = merge_prescriptive_element_metadata(
        {
            "element_metadata": {"link_kind": "tel"},
            "gap_code": "missing_tracking",
            "expected_contract": {"datalayer_event_name": "internalcampaignClick"},
            "prescriptive_mode": True,
        }
    )
    assert merged["link_kind"] == "tel"
    assert merged["gap_code"] == "missing_tracking"
    assert merged["expected_contract"]["datalayer_event_name"] == "internalcampaignClick"
    assert merged["prescriptive_mode"] is True


def test_enrich_scenario_api_dict_promotes_metadata_fields():
    enriched = enrich_scenario_api_dict(
        {
            "scenario_id": "click_to_phone_tracking",
            "element_metadata": {
                "gap_code": "wrong_beacon_type",
                "expected_contract": {"interaction_filter_key": "click_phone"},
            },
        }
    )
    assert enriched["gap_code"] == "wrong_beacon_type"
    assert enriched["expected_contract"]["interaction_filter_key"] == "click_phone"

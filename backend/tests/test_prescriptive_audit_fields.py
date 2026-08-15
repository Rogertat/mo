"""Tests for prescriptive field persistence helpers."""

from datetime import datetime, timezone

from models import AnalyticsPresenceScenario
from core.audit.prescriptive_audit_fields import (
    enrich_scenario_api_dict,
    merge_prescriptive_element_metadata,
    prepare_scenario_db_kwargs,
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


def test_prepare_scenario_db_kwargs_persists_prescriptive_and_taxonomy_fields():
    """Live crawl persistence must include the same columns as final audit save."""
    kwargs = prepare_scenario_db_kwargs(
        {
            "scenario_id": "click_to_phone_tracking",
            "scenario_title": "Phone Click",
            "status": "FAIL",
            "category": "Interaction Probe",
            "details": "Prescriptive audit: FAIL (missing_tracking)",
            "ui_details": "Phone link clicked with no tracking beacon",
            "recommendation": "Implement tel link tracking",
            "evidence": ["Button: tel:+123"],
            "source_url": "https://example.com/contact",
            "interaction_filter_key": "click_phone",
            "element_metadata": {
                "link_kind": "tel",
                "control_label": "Call Us",
                "placement_id": "header_nav",
            },
            "gap_code": "missing_tracking",
            "expected_contract": {"datalayer_event_name": "internalcampaignClick"},
            "prescriptive_mode": True,
            "detected_interaction_filter_key": "hover",
            "runtime_interaction_filter_key": "button_click",
            "final_interaction_filter_key": "button_click",
            "classification_source": "runtime_beacon_override",
        }
    )
    assert kwargs["interaction_filter_key"] == "click_phone"
    assert kwargs["category"] == "Interaction Probe"
    assert kwargs["ui_details"] == "Phone link clicked with no tracking beacon"
    assert kwargs["source_url"] == "https://example.com/contact"
    assert kwargs["element_metadata"]["control_label"] == "Call Us"
    assert kwargs["element_metadata"]["gap_code"] == "missing_tracking"
    assert kwargs["element_metadata"]["expected_contract"]["datalayer_event_name"] == "internalcampaignClick"
    assert kwargs["element_metadata"]["detected_interaction_filter_key"] == "hover"
    assert kwargs["element_metadata"]["final_interaction_filter_key"] == "button_click"
    assert kwargs["element_metadata"]["classification_source"] == "runtime_beacon_override"
    assert kwargs["evidence"][0].startswith("__METADATA_SOURCE_URL__:")
    assert "Button: tel:+123" in kwargs["evidence"]


def test_prepare_scenario_db_kwargs_uses_fallback_source_url():
    kwargs = prepare_scenario_db_kwargs(
        {"scenario_id": "scroll_depth_tracking", "scenario_title": "Scroll", "status": "PASS"},
        fallback_source_url="https://example.com/about",
    )
    assert kwargs["source_url"] == "https://example.com/about"
    assert kwargs["evidence"][0] == "__METADATA_SOURCE_URL__:https://example.com/about__"
    assert kwargs["interaction_filter_key"] == "scroll"


def test_prepare_scenario_db_kwargs_fills_missing_filter_key_at_write_time():
    """T09: writers resolve taxonomy keys before DB insert (no read soft-fill)."""
    kwargs = prepare_scenario_db_kwargs(
        {
            "scenario_id": "aep_cta_1",
            "scenario_title": "CTA",
            "status": "FAIL",
            "element_metadata": {"link_kind": "cta"},
        }
    )
    assert kwargs["interaction_filter_key"] in {"button_click", "cta"}
    assert kwargs["interaction_filter_key"] is not None


def test_prepare_scenario_db_kwargs_preserves_probe_filter_key():
    kwargs = prepare_scenario_db_kwargs(
        {
            "scenario_id": "aep_cta_1",
            "scenario_title": "Phone",
            "status": "FAIL",
            "interaction_filter_key": "click_phone",
            "element_metadata": {"link_kind": "cta"},
        }
    )
    assert kwargs["interaction_filter_key"] == "click_phone"


def test_analytics_presence_scenario_accepts_structured_gap_details():
    """GTM GA4 scenarios persist structured gap_details dicts in element_metadata."""
    payload = enrich_scenario_api_dict(
        {
            "id": 1,
            "audit_id": 89,
            "created_date": datetime.now(timezone.utc),
            "scenario_id": "ga4_duplicate_events",
            "scenario_title": "Duplicate GA4 events via GTM",
            "status": "WARN",
            "element_metadata": {
                "gap_details": [
                    {
                        "event_name": "page_view",
                        "measurement_id": "G-031808",
                        "count": 2,
                    }
                ],
            },
        }
    )
    scenario = AnalyticsPresenceScenario.model_validate(payload)
    assert scenario.gap_details == [
        {
            "event_name": "page_view",
            "measurement_id": "G-031808",
            "count": 2,
        }
    ]


def test_analytics_presence_scenario_accepts_string_gap_details():
    payload = {
        "id": 2,
        "audit_id": 90,
        "created_date": datetime.now(timezone.utc),
        "scenario_id": "gtm_cta_tracking",
        "scenario_title": "CTA tracking",
        "status": "FAIL",
        "gap_details": ["No data layer push for 'cta_click' after interaction"],
    }
    scenario = AnalyticsPresenceScenario.model_validate(payload)
    assert scenario.gap_details == [
        "No data layer push for 'cta_click' after interaction"
    ]

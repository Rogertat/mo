"""Scroll subtype rows receive expected_contract for Technical Fix snippets."""

from core.interaction.probes.prescriptive_probe import (
    enrich_scroll_scenario_prescriptive,
    enrich_scroll_subtype_scenarios_prescriptive,
)


def _horizontal_fail_scenario():
    return {
        "scenario_id": "horizontal_scroll_tracking",
        "scenario_title": "Horizontal Scroll Tracking",
        "status": "FAIL",
        "details": "Horizontal scroll containers=1, scrolled=1 — NO Adobe Launch /b/ss/ scroll beacon fired",
        "evidence": ["containers=1"],
        "recommendation": "Deploy Adobe Launch scroll tracking for this pattern.",
        "interaction_filter_key": "horizontal_scroll",
    }


def test_horizontal_scroll_subtype_gets_expected_contract_from_site_push():
    page_pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Horizontal scroll", "component": "carousel"},
        }
    ]
    enriched = enrich_scroll_scenario_prescriptive(
        _horizontal_fail_scenario(),
        platform="adobe_launch",
        interaction_filter_key="horizontal_scroll",
        datalayer_pushes=page_pushes,
    )
    contract = enriched.get("expected_contract")
    assert isinstance(contract, dict)
    assert contract.get("datalayer_event_name") == "scrollInteraction"
    assert contract.get("interaction_filter_key") == "horizontal_scroll"


def test_vertical_scroll_launch_ignores_ga4_synthetic_scroll_depth_label():
    """Launch enrich must not adopt GA4 'Scroll Depth' when site pushes scrollInteraction."""
    page_pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Vertical scroll", "percent": 25},
        }
    ]
    ga4_events = [
        {
            "type": "GA4",
            "is_scroll_event": True,
            "event_name": "Scroll Depth",
            "percent": 50,
            "url": "https://www.google-analytics.com/g/collect?v=2&en=scroll",
        }
    ]
    enriched = enrich_scroll_scenario_prescriptive(
        {
            "scenario_id": "scroll_depth_tracking",
            "scenario_title": "Scroll Depth Tracking",
            "status": "INFO",
            "details": "baseline",
            "evidence": [],
            "interaction_filter_key": "scroll",
        },
        platform="adobe_launch",
        interaction_filter_key="scroll",
        datalayer_pushes=page_pushes,
        scroll_events=ga4_events,
    )
    assert enriched.get("expected_event_name") == "scrollInteraction"
    contract = enriched.get("expected_contract") or {}
    assert contract.get("datalayer_event_name") == "scrollInteraction"


def test_vertical_scroll_launch_no_site_event_is_not_present():
    enriched = enrich_scroll_scenario_prescriptive(
        {
            "scenario_id": "scroll_depth_tracking",
            "scenario_title": "Scroll Depth Tracking",
            "status": "FAIL",
            "details": "baseline",
            "evidence": [],
            "interaction_filter_key": "scroll",
        },
        platform="adobe_launch",
        interaction_filter_key="scroll",
        datalayer_pushes=[{"event": "gtm.js"}, {"event": "pageLoad"}],
        scroll_events=[
            {
                "type": "GA4",
                "is_scroll_event": True,
                "event_name": "Scroll Depth",
                "percent": 100,
            }
        ],
    )
    assert enriched.get("status") == "INFO"
    assert enriched.get("expected_event_name") == ""
    assert "Not Present" in str(enriched.get("recommendation") or "")


def test_enrich_scroll_subtype_batch_preserves_rows():
    scenarios = enrich_scroll_subtype_scenarios_prescriptive(
        [_horizontal_fail_scenario()],
        page_datalayer_pushes=[
            {
                "event": "scrollInteraction",
                "scroll": {"subtype": "Horizontal scroll", "component": "carousel"},
            }
        ],
        discovery_mode="prescriptive",
        audit_type="launch",
    )
    assert len(scenarios) == 1
    assert scenarios[0].get("expected_contract")

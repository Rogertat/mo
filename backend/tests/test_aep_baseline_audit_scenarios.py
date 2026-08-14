"""AEP Web SDK baseline scenarios must survive infrastructure and interaction scope filters."""

from __future__ import annotations

from core.audit.engines.aep import AepWebSdkAuditEngine
from core.audit.infrastructure_scenarios import (
    AEP_BASELINE_SCENARIO_IDS,
    filter_out_infrastructure_scenarios,
)
from core.audit.interaction_scope import (
    InteractionScopeRunner,
    filter_out_of_scope_interaction_scenarios,
)


def _baseline_scenarios():
    return [
        {
            "scenario_id": "aep_alloy_launch",
            "status": "WARN",
        },
        {
            "scenario_id": "aep_config_id",
            "status": "WARN",
        },
        {
            "scenario_id": "aep_page_view",
            "status": "FAIL",
        },
        {
            "scenario_id": "button_click_tracking",
            "status": "WARN",
            "interaction_filter_key": "cta",
        },
    ]


def test_infrastructure_filter_preserves_aep_baseline_ids():
    filtered = filter_out_infrastructure_scenarios(
        _baseline_scenarios(),
        preserve_ids=AEP_BASELINE_SCENARIO_IDS,
    )
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {
        "aep_alloy_launch",
        "aep_config_id",
        "aep_page_view",
        "button_click_tracking",
    }


def test_infrastructure_filter_without_preserve_strips_aep_baseline():
    filtered = filter_out_infrastructure_scenarios(_baseline_scenarios())
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"button_click_tracking"}


def test_scope_filter_keeps_aep_baseline_when_only_cta_scoped():
    runner = InteractionScopeRunner(interaction_scope=["cta"])
    filtered = filter_out_of_scope_interaction_scenarios(
        _baseline_scenarios(),
        runner,
        always_keep_scenario_ids=AEP_BASELINE_SCENARIO_IDS,
    )
    ids = {s["scenario_id"] for s in filtered}
    assert "aep_page_view" in ids
    assert "button_click_tracking" in ids
    assert len(ids) == 4


def test_scope_filter_drops_cta_when_not_in_scope_but_keeps_baseline():
    runner = InteractionScopeRunner(interaction_scope=["form"])
    filtered = filter_out_of_scope_interaction_scenarios(
        _baseline_scenarios(),
        runner,
        always_keep_scenario_ids=AEP_BASELINE_SCENARIO_IDS,
    )
    ids = {s["scenario_id"] for s in filtered}
    assert "button_click_tracking" not in ids
    assert "aep_config_id" in ids


def test_ensure_aep_scenario_results_adds_fallback_when_empty():
    rows = AepWebSdkAuditEngine._ensure_aep_scenario_results(
        [],
        {"alloy_object_present": False, "has_interact_ee": False},
    )
    assert len(rows) == 1
    assert rows[0]["scenario_id"] == "aep_audit_no_scoped_results"
    assert rows[0]["status"] == "FAIL"


def test_page_load_baseline_emits_alloy_config_and_page_view_only():
    """Page Load keeps alloy + config + page view; ee/interact noise rows are omitted."""
    engine = AepWebSdkAuditEngine(None)
    detection = {
        "websdk_detected_via_ee": True,
        "ee_interact_calls": 1,
        "interact_ee_requests": [
            "https://adobedc.demdex.net/ee/v1/interact?configId=test",
            "https://edge.adobedc.net/ee/ind1/v1/collect?configId=test",
        ],
        "has_interact_ee": True,
        "alloy_object_present": True,
        "launch_scripts": ["https://assets.adobedtm.com/launch-abc.min.js"],
        "config_id": "test",
        "has_valid_page_view": True,
        "page_view_evidence": ["page view ok"],
        "ee_event_records": [{"eventType": "web.webpagedetails.pageViews"}],
        "ee_event_issues": [],
        "ee_classification_counts": {},
        "xdm_payloads": [],
    }
    rows = engine._generate_aep_scenario_results(detection, None, None, None)
    ids = {r["scenario_id"] for r in rows}
    assert {"aep_alloy_launch", "aep_config_id", "aep_page_view"} <= ids
    assert "aep_ee_interact_active" not in ids
    assert "aep_interact_ee" not in ids
    assert "aep_ee_events_present" not in ids
    page_view = next(r for r in rows if r["scenario_id"] == "aep_page_view")
    assert page_view["status"] == "PASS"


def test_click_tracking_aggregate_omitted_when_per_button_cta_ran():
    """Per-button aep_cta_* rows replace the aggregate aep_click_tracking_classified summary."""
    engine = AepWebSdkAuditEngine(None)
    detection = {
        "websdk_detected_via_ee": True,
        "ee_interact_calls": 1,
        "has_interact_ee": True,
        "alloy_object_present": True,
        "launch_scripts": [],
        "config_id": "test",
        "has_valid_page_view": True,
        "page_view_evidence": [],
        "ee_event_records": [],
        "ee_event_issues": [],
        "ee_classification_counts": {},
        "xdm_payloads": [],
    }
    cta_results = {
        "cta_scenarios": [
            {
                "scenario_id": "aep_cta_1",
                "scenario_title": "AEP Button Click - Shop Women's",
                "status": "PASS",
                "interaction_filter_key": "text_link",
            }
        ]
    }
    rows = engine._generate_aep_scenario_results(detection, cta_results, None, None)
    ids = {r["scenario_id"] for r in rows}
    assert "aep_click_tracking_classified" not in ids


def test_click_tracking_aggregate_kept_when_no_per_button_cta():
    engine = AepWebSdkAuditEngine(None)
    detection = {
        "websdk_detected_via_ee": True,
        "ee_interact_calls": 0,
        "has_interact_ee": False,
        "alloy_object_present": True,
        "launch_scripts": [],
        "config_id": "test",
        "has_valid_page_view": True,
        "page_view_evidence": [],
        "ee_event_records": [],
        "ee_event_issues": [],
        "ee_classification_counts": {},
        "xdm_payloads": [],
    }
    rows = engine._generate_aep_scenario_results(detection, None, None, None)
    assert any(r["scenario_id"] == "aep_click_tracking_classified" for r in rows)

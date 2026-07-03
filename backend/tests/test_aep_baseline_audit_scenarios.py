"""AEP Web SDK baseline scenarios must survive infrastructure and interaction scope filters."""

from __future__ import annotations

from services.aep_websdk_audit_engine import AepWebSdkAuditEngine
from services.audit_infrastructure_scenarios import (
    AEP_BASELINE_SCENARIO_IDS,
    filter_out_infrastructure_scenarios,
)
from services.audit_interaction_scope import (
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
            "scenario_id": "aep_interact_ee",
            "status": "FAIL",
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
        "aep_interact_ee",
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
    assert "aep_interact_ee" in ids
    assert "aep_page_view" in ids
    assert "button_click_tracking" in ids
    assert len(ids) == 5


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

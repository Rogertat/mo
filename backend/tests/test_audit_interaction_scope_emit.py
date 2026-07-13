"""Tests for interaction-scope gating of emitted audit scenario rows."""

from __future__ import annotations

import pytest

from core.audit.interaction_filter_service import invalidate_audit_interaction_filters_cache
from core.audit.interaction_scope import (
    GATE_INFRASTRUCTURE,
    InteractionScopeRunner,
    filter_out_of_scope_interaction_scenarios,
    is_click_tracking_scenario_id,
    is_scroll_tracking_scenario_id,
    scope_is_exclusively_infrastructure,
    scope_keys_include_gate,
    should_emit_click_tracking_scenario,
    should_emit_scroll_tracking_scenario,
    validate_interaction_scope_for_audit_type,
)


@pytest.fixture(autouse=True)
def _cold_filter_cache():
    # Guard against filter-cache state leaked by earlier tests in a full-suite
    # run (the cache is a process-wide module global).
    invalidate_audit_interaction_filters_cache()
    yield


def _sample_scenarios():
    return [
        {
            "scenario_id": "adobe_analytics_beacons",
            "status": "FAIL",
            "interaction_filter_key": "page_load",
        },
        {
            "scenario_id": "page404_error_tagging",
            "status": "FAIL",
            "interaction_filter_key": "page_load",
        },
        {
            "scenario_id": "button_click_tracking",
            "status": "WARN",
            "interaction_filter_key": "button_click",
        },
        {
            "scenario_id": "scroll_depth_tracking",
            "status": "WARN",
            "interaction_filter_key": "scroll",
        },
    ]


def test_page_load_only_drops_click_and_scroll_rows():
    runner = InteractionScopeRunner(interaction_scope=["page_load"])
    filtered = filter_out_of_scope_interaction_scenarios(_sample_scenarios(), runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"adobe_analytics_beacons", "page404_error_tagging"}
    assert not should_emit_click_tracking_scenario(runner)
    assert not should_emit_scroll_tracking_scenario(runner)


def test_cta_scope_keeps_click_row_only():
    runner = InteractionScopeRunner(interaction_scope=["page_load", "button_click"])
    filtered = filter_out_of_scope_interaction_scenarios(_sample_scenarios(), runner)
    ids = {s["scenario_id"] for s in filtered}
    assert "button_click_tracking" in ids
    assert "scroll_depth_tracking" not in ids
    assert should_emit_click_tracking_scenario(runner)
    assert not should_emit_scroll_tracking_scenario(runner)


def test_scroll_scope_keeps_scroll_row_only():
    runner = InteractionScopeRunner(interaction_scope=["page_load", "scroll"])
    filtered = filter_out_of_scope_interaction_scenarios(_sample_scenarios(), runner)
    ids = {s["scenario_id"] for s in filtered}
    assert "scroll_depth_tracking" in ids
    assert "button_click_tracking" not in ids


def test_unscoped_audit_keeps_all_rows():
    runner = InteractionScopeRunner(interaction_scope=None)
    filtered = filter_out_of_scope_interaction_scenarios(_sample_scenarios(), runner)
    assert len(filtered) == 4
    assert should_emit_click_tracking_scenario(runner)
    assert should_emit_scroll_tracking_scenario(runner)


def test_no_runner_keeps_all_rows():
    filtered = filter_out_of_scope_interaction_scenarios(_sample_scenarios(), None)
    assert len(filtered) == 4


def test_cta_scope_keeps_aep_baseline_rows_without_page_load_key():
    runner = InteractionScopeRunner(interaction_scope=["button_click"])
    scenarios = [
        {"scenario_id": "aep_interact_ee", "status": "FAIL"},
        {
            "scenario_id": "button_click_tracking",
            "status": "WARN",
            "interaction_filter_key": "button_click",
        },
    ]
    from core.audit.infrastructure_scenarios import AEP_BASELINE_SCENARIO_IDS

    filtered = filter_out_of_scope_interaction_scenarios(
        scenarios,
        runner,
        always_keep_scenario_ids=AEP_BASELINE_SCENARIO_IDS,
    )
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"aep_interact_ee", "button_click_tracking"}


def test_unclassified_rows_are_dropped_when_scoped():
    runner = InteractionScopeRunner(interaction_scope=["button_click"])
    scenarios = [
        {"scenario_id": "unknown_scenario", "status": "WARN"},
        {"scenario_id": "button_click_tracking", "status": "WARN", "interaction_filter_key": "button_click"},
    ]
    filtered = filter_out_of_scope_interaction_scenarios(scenarios, runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"button_click_tracking"}


def test_aep_cta_prefix_rows_kept_when_button_click_scoped():
    runner = InteractionScopeRunner(interaction_scope=["button_click", "cta"])
    scenarios = [
        {
            "scenario_id": "aep_cta_1",
            "status": "FAIL",
            "details": "No /interact or /ee request in click window",
            "interaction_filter_key": "button_click",
        },
        {
            "scenario_id": "scroll_depth_tracking",
            "status": "FAIL",
            "interaction_filter_key": "scroll",
        },
    ]
    filtered = filter_out_of_scope_interaction_scenarios(scenarios, runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"aep_cta_1"}


def test_location_scope_drops_unkeyed_click_and_scroll_placeholders():
    runner = InteractionScopeRunner(interaction_scope=["location"])
    scenarios = [
        {"scenario_id": "button_click_tracking", "status": "WARN"},
        {"scenario_id": "scroll_depth_tracking", "status": "WARN"},
        {
            "scenario_id": "location_interaction_tracking",
            "status": "FAIL",
            "element_metadata": {"interaction_kind": "location"},
        },
    ]
    filtered = filter_out_of_scope_interaction_scenarios(scenarios, runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"location_interaction_tracking"}
    assert filtered[0]["interaction_filter_key"] == "location"


def test_search_scope_keeps_internal_search_probe_row():
    runner = InteractionScopeRunner(interaction_scope=["search"])
    scenarios = [
        {
            "scenario_id": "internal_search_tracking",
            "status": "FAIL",
            "interaction_filter_key": "search",
        },
        {
            "scenario_id": "button_click_tracking",
            "status": "WARN",
            "interaction_filter_key": "button_click",
        },
    ]
    filtered = filter_out_of_scope_interaction_scenarios(scenarios, runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"internal_search_tracking"}


def test_gtm_and_aep_scenario_ids_are_classified():
    assert is_click_tracking_scenario_id("gtm_cta_tracking")
    assert is_click_tracking_scenario_id("aep_click_tracking_classified")
    assert is_click_tracking_scenario_id("aep_cta_1")
    assert is_scroll_tracking_scenario_id("aep_scroll_depth")
    assert not is_click_tracking_scenario_id("adobe_analytics_beacons")
    assert not is_scroll_tracking_scenario_id("page404_error_tagging")


def test_page_load_only_drops_gtm_and_aep_interaction_rows():
    runner = InteractionScopeRunner(interaction_scope=["page_load"])
    scenarios = [
        {
            "scenario_id": "adobe_analytics_beacons",
            "status": "PASS",
            "interaction_filter_key": "page_load",
        },
        {
            "scenario_id": "gtm_cta_tracking",
            "status": "FAIL",
            "interaction_filter_key": "button_click",
        },
        {
            "scenario_id": "aep_click_tracking_classified",
            "status": "FAIL",
            "interaction_filter_key": "button_click",
        },
        {
            "scenario_id": "aep_scroll_depth",
            "status": "WARN",
            "interaction_filter_key": "scroll",
        },
        {
            "scenario_id": "page404_error_tagging",
            "status": "FAIL",
            "interaction_filter_key": "page_load",
        },
    ]
    filtered = filter_out_of_scope_interaction_scenarios(scenarios, runner)
    ids = {s["scenario_id"] for s in filtered}
    assert ids == {"adobe_analytics_beacons", "page404_error_tagging"}


def test_scope_keys_include_gate_uses_db_mapped_keys():
    assert scope_keys_include_gate(["page_load"], GATE_INFRASTRUCTURE) is True
    assert scope_keys_include_gate(["cta"], GATE_INFRASTRUCTURE) is False
    assert scope_keys_include_gate([], GATE_INFRASTRUCTURE) is False
    assert scope_keys_include_gate(None, GATE_INFRASTRUCTURE) is False


def test_scope_is_exclusively_infrastructure():
    assert scope_is_exclusively_infrastructure(["page_load"]) is True
    assert scope_is_exclusively_infrastructure(["page_load", "cta"]) is False
    assert scope_is_exclusively_infrastructure([]) is False


def test_validate_interaction_scope_for_audit_type_accepts_supported_keys():
    validate_interaction_scope_for_audit_type(["button_click", "form"], "launch")


def test_validate_interaction_scope_for_audit_type_rejects_unsupported_keys():
    import pytest

    with pytest.raises(ValueError, match="not supported"):
        validate_interaction_scope_for_audit_type(["not_a_real_key"], "launch")

"""Presence / Accuracy / Coverage scoring + page collection ok semantics."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.audit.scoring import (
    calculate_layered_validation_scores,
    calculate_weighted_health_score,
)


def test_layered_scores_exclude_info_from_accuracy():
    scenarios = [
        {
            "scenario_id": "cdp_aep_websdk_page_load",
            "interaction_filter_key": "page_load",
            "status": "PASS",
        },
        {
            "scenario_id": "cdp_aep_websdk_button_click",
            "interaction_filter_key": "button_click",
            "status": "FAIL",
        },
        {
            "scenario_id": "cdp_aep_websdk_login",
            "interaction_filter_key": "login",
            "status": "INFO",
        },
        {
            "scenario_id": "cdp_aep_websdk_search",
            "interaction_filter_key": "search",
            "status": "INFO",
        },
    ]
    layered = calculate_layered_validation_scores(scenarios)
    assert layered["presence_score"] == 100
    assert layered["not_applicable"] == 2
    assert layered["executed"] == 2
    assert layered["passed"] == 1
    assert layered["failed"] == 1
    # Accuracy = 1 PASS / 2 executed = 50
    assert layered["accuracy_score"] == 50
    # Coverage = 2 executed / 4 total = 50
    assert layered["coverage_score"] == 50
    assert 0 < layered["page_score"] < 100


def test_weighted_health_ignores_info_denominator():
    with_info = [
        {"scenario_id": "page_load", "scenario_title": "Page View", "status": "PASS"},
        {"scenario_id": "button_click", "scenario_title": "Button", "status": "PASS"},
        {"scenario_id": "login", "scenario_title": "Login", "status": "INFO"},
        {"scenario_id": "search", "scenario_title": "Search", "status": "INFO"},
    ]
    without_info = [
        {"scenario_id": "page_load", "scenario_title": "Page View", "status": "PASS"},
        {"scenario_id": "button_click", "scenario_title": "Button", "status": "PASS"},
    ]
    a = calculate_weighted_health_score(with_info)
    b = calculate_weighted_health_score(without_info)
    assert a["health_score"] == b["health_score"] == 100


@pytest.mark.asyncio
async def test_collect_page_ok_true_when_scenarios_fail():
    from core.audit.page_scan import cdp_runner

    fail_scenarios = [
        {
            "scenario_id": "cdp_aep_websdk_page_load",
            "interaction_filter_key": "page_load",
            "status": "PASS",
        },
        {
            "scenario_id": "cdp_aep_websdk_button_click",
            "interaction_filter_key": "button_click",
            "status": "FAIL",
        },
    ]
    with patch("core.browser.nodriver_pool.nodriver_enabled", return_value=True):
        with patch(
            "core.audit.cdp_slice.runner.run_cdp_interaction_slice",
            new_callable=AsyncMock,
            return_value=fail_scenarios,
        ):
            result = await cdp_runner.collect_page_via_cdp(
                "https://example.com/",
                platforms=["aep_websdk"],
                interaction_scope=["page_load", "button_click"],
            )
    assert result["ok"] is True
    assert result["failed_count"] == 1
    assert result["passed_count"] == 1
    assert result["scenario_count"] == 2


def test_apply_terminal_stamps_validation_layers():
    from types import SimpleNamespace

    from core.audit.aggregation.runtime_finish import apply_terminal_audit_fields

    audit = SimpleNamespace(
        overall_status="RUNNING",
        health_score=0,
        total_scenarios=0,
        passed_scenarios=0,
        failed_scenarios=0,
        warning_scenarios=0,
        recommendations=["Audit in progress..."],
        technical_details={},
        evidence_summary={},
    )
    scenarios = [
        {
            "scenario_id": "cdp_aep_websdk_page_load",
            "scenario_title": "AEP Web SDK Page View",
            "interaction_filter_key": "page_load",
            "status": "PASS",
        },
        {
            "scenario_id": "cdp_aep_websdk_button_click",
            "scenario_title": "Button",
            "interaction_filter_key": "button_click",
            "status": "FAIL",
        },
        {
            "scenario_id": "cdp_aep_websdk_login",
            "scenario_title": "Login",
            "interaction_filter_key": "login",
            "status": "INFO",
        },
    ]
    out = apply_terminal_audit_fields(
        audit, scenarios=scenarios, completeness_status="complete"
    )
    assert "validation_layers" in audit.technical_details
    assert audit.evidence_summary.get("presence_score") == 100
    assert audit.evidence_summary.get("accuracy_score") == 50
    assert out["presence_score"] == 100
    assert out["accuracy_score"] == 50
    # INFO must not zero health just by existing
    assert audit.health_score > 0

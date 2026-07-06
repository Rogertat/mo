"""
Offline vertical-slice test: prescriptive phone probe → scenario → heal goals.

Simulates the greenfield path documented in 07-Heal-Deploy-Integration.md without
Playwright or a live Adobe property.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from services.launch_auto_heal.core.metrics_matcher import heal_row_matches_metric, list_metric_specs_from_goals
from services.launch_auto_heal.core.deploy_plan import validate_heal_deploy_project_data
from services.goal_generator import SOURCE_BLUEPRINT_GENERATED, generate_from_contract_dicts
from services.interaction_probes.beacon_capture import CaptureResult, CapturedBeacon
from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.prescriptive_audit_fields import enrich_scenario_api_dict, merge_prescriptive_element_metadata
from services.tracking_contract_comparator import (
    GAP_MISSING_TRACKING,
    apply_comparison_to_scenario,
    build_observed_tracking,
    compare,
)
from services.tracking_contract_generator import generate_contract


def _phone_element() -> dict:
    return {
        "text": "Call Us",
        "href": "tel:+18005551212",
        "control_label": "Call Us",
    }


def _phone_heal_row(scenario: dict) -> dict:
    return {
        "scenario_id": scenario["scenario_id"],
        "scenario_title": scenario["scenario_title"],
        "category": "Button / CTA",
        "status": scenario["status"],
    }


async def _run_missing_tracking_probe() -> dict:
    empty_capture = CaptureResult(beacons=[], datalayer_pushes=[])
    with patch(
        "services.interaction_probes.prescriptive_probe.capture_tracking_during",
        new_callable=AsyncMock,
        return_value=empty_capture,
    ):
        return await evaluate_probe_interaction(
            AsyncMock(),
            AsyncMock(),
            scenario_id="click_to_phone_tracking",
            scenario_title="Click to Phone Tracking",
            interaction_filter_key="click_phone",
            element=_phone_element(),
            prescriptive_mode=True,
            platform="adobe_launch",
            link_kind="tel",
            control_label="Call Us",
            evidence_lines=['Target Element: <a href="tel:+18005551212">'],
        )


def test_prescriptive_phone_probe_missing_tracking_e2e():
    """Probe with no beacons → FAIL + contract → blueprint goals validate for heal."""
    scenario = asyncio.run(_run_missing_tracking_probe())

    assert scenario["prescriptive_mode"] is True
    assert scenario["status"] == "FAIL"
    assert scenario["gap_code"] == GAP_MISSING_TRACKING
    assert scenario["interaction_filter_key"] == "click_phone"
    assert scenario.get("expected_contract") is not None
    assert scenario["expected_contract"]["datalayer_event_name"] == "internalcampaignClick"

    persisted = merge_prescriptive_element_metadata(scenario)
    api_row = enrich_scenario_api_dict(
        {
            "scenario_id": scenario["scenario_id"],
            "element_metadata": persisted,
        }
    )
    assert api_row["gap_code"] == GAP_MISSING_TRACKING
    assert api_row["expected_contract"]["interaction_filter_key"] == "click_phone"

    goal_payload = generate_from_contract_dicts([scenario["expected_contract"]])
    goals = goal_payload["goals"]
    assert goal_payload["metric_count"] == 1
    assert goal_payload["metrics"][0]["metadata"]["source"] == SOURCE_BLUEPRINT_GENERATED

    specs = list_metric_specs_from_goals(goals)
    assert len(specs) == 1
    assert heal_row_matches_metric(specs[0], _phone_heal_row(scenario))

    message = validate_heal_deploy_project_data(
        {"goals": goals},
        heal_context={
            "scenario_ids": ["click_to_phone_tracking"],
            "requires_tracking_rules": True,
        },
    )
    assert message is None


async def _run_pass_probe() -> dict:
    link_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Call+Us&events=event10"
    )
    capture = CaptureResult(
        beacons=[CapturedBeacon(url=link_url, post_data="")],
        datalayer_pushes=[
            {
                "event": "internalcampaignClick",
                "internalCampaign": {
                    "ctatext": "Call Us",
                    "category": "Phone Click",
                    "title": "Call Us",
                },
            }
        ],
    )
    with patch(
        "services.interaction_probes.prescriptive_probe.capture_tracking_during",
        new_callable=AsyncMock,
        return_value=capture,
    ):
        return await evaluate_probe_interaction(
            AsyncMock(),
            AsyncMock(),
            scenario_id="click_to_phone_tracking",
            scenario_title="Click to Phone Tracking",
            interaction_filter_key="click_phone",
            element=_phone_element(),
            prescriptive_mode=True,
            platform="adobe_launch",
            link_kind="tel",
            control_label="Call Us",
        )


def test_prescriptive_phone_probe_pass_e2e():
    """Correct DL + link beacon → PASS with expected_contract retained for audit UI."""
    scenario = asyncio.run(_run_pass_probe())

    assert scenario["status"] == "PASS"
    assert scenario.get("gap_code") in (None, "")
    assert scenario["expected_contract"]["datalayer_event_name"] == "internalcampaignClick"


def test_prescriptive_phone_comparator_to_heal_without_async_probe():
    """Direct comparator chain when probe capture is not exercised (CI smoke)."""
    expected = generate_contract("click_phone", "adobe_launch", _phone_element())
    assert expected is not None

    result = compare(expected, build_observed_tracking())
    scenario = apply_comparison_to_scenario(
        {
            "scenario_id": "click_to_phone_tracking",
            "scenario_title": "Click to Phone Tracking",
            "status": "FAIL",
            "evidence": [],
        },
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )
    goals = generate_from_contract_dicts([scenario["expected_contract"]])["goals"]
    assert validate_heal_deploy_project_data(
        {"goals": goals},
        heal_context={
            "scenario_ids": ["click_to_phone_tracking"],
            "requires_tracking_rules": True,
        },
    ) is None

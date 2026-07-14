"""
Offline vertical-slice test: prescriptive phone probe → scenario → heal goals.

Simulates the greenfield path documented in 07-Heal-Deploy-Integration.md without
Playwright or a live Adobe property.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from core.heal.launch.core.metrics_matcher import heal_row_matches_metric, list_metric_specs_from_goals
from core.heal.launch.core.deploy_plan import validate_heal_deploy_project_data
from core.contract.goal_generator import SOURCE_BLUEPRINT_GENERATED, generate_from_contract_dicts
from core.interaction.probes.beacon_capture import CaptureResult, CapturedBeacon
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.audit.prescriptive_audit_fields import enrich_scenario_api_dict, merge_prescriptive_element_metadata
from core.contract.comparator import (
    GAP_MISSING_TRACKING,
    apply_comparison_to_scenario,
    build_observed_tracking,
    compare,
)
from core.contract.generator import generate_contract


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
        "core.interaction.probes.prescriptive_probe.capture_tracking_during",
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
    """Probe with no site DL push → FAIL missing_datalayer (no blueprint invent)."""
    from core.contract.comparator import GAP_MISSING_DATALAYER
    from core.contract.goal_generator_from_observed import SOURCE_NO_SITE_EVENT

    scenario = asyncio.run(_run_missing_tracking_probe())

    assert scenario["prescriptive_mode"] is True
    assert scenario["status"] == "FAIL"
    assert scenario["gap_code"] == GAP_MISSING_DATALAYER
    assert scenario["interaction_filter_key"] == "click_phone"
    assert scenario.get("expected_event_source") == SOURCE_NO_SITE_EVENT
    # Blueprint fallback disabled — no invented clickInteraction contract.
    assert not scenario.get("expected_contract")

async def _run_pass_probe() -> dict:
    link_url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Call+Us&events=event10"
    )
    capture = CaptureResult(
        beacons=[CapturedBeacon(url=link_url, post_data="")],
        datalayer_pushes=[
            {
                "event": "clickInteraction",
                "clickInteraction": {
                    "label": "Call Us",
                    "category": "Click to phone",
                    "subtype": "Click to phone",
                    "placement": "header_nav",
                },
            }
        ],
    )
    with patch(
        "core.interaction.probes.prescriptive_probe.capture_tracking_during",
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
    assert scenario["expected_contract"]["datalayer_event_name"] == "clickInteraction"


def test_prescriptive_phone_comparator_to_heal_without_async_probe():
    """Direct comparator chain using a site-inferred contract (not blueprint event)."""
    from core.contract.goal_generator_from_observed import infer_contract_from_push

    expected = infer_contract_from_push(
        {
            "event": "clickInteraction",
            "clickInteraction": {
                "label": "Call Us",
                "category": "Click to phone",
            },
        },
        interaction_filter_key="click_phone",
        scenario_id="click_to_phone_tracking",
        platform="adobe_launch",
        prefer_observed_event=True,
    )
    assert expected is not None
    assert expected.datalayer_event_name == "clickInteraction"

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

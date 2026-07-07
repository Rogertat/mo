"""Per-bucket orchestrator integration tests for launch_auto_heal (Phase 5)."""

from __future__ import annotations

import pytest

from services.launch_auto_heal.core.gap_resolver import GapCode, Platform
from services.launch_auto_heal.interactions.registry import get_profile_for_row
from services.launch_auto_heal.orchestrator.interaction_heal_orchestrator import (
    HealRowRequest,
    InteractionHealOrchestrator,
)
from services.tracking_contract_generator import TrackingContract


def _contract(event_name: str = "testEvent", filter_key: str = "cta"):
    return TrackingContract(
        interaction_filter_key=filter_key,
        platform="launch",
        expected_datalayer_push={"label": "x"},
        datalayer_event_name=event_name,
        datalayer_root="interaction",
        event_trigger_type="click",
        beacon_type="lnk_o",
        required_field_paths=["label"],
        issue_types=["Button / CTA"],
    )


MVP_BUCKET_CASES = [
    ("adobe_launch", "Page Load", "page_load", "page_load"),
    ("pagename_detection", "Page Load", "page_load", "page_load"),
    ("button_click_tracking", "Click", "click", "cta"),
    ("click_to_phone_tracking", "Click", "click", "click_phone"),
    ("scroll_depth_tracking", "Scroll", "scroll", "scroll"),
    ("internal_search_tracking", "Search", "search", "search"),
    ("form_tracking_0_formstart", "Form", "form", "form"),
    ("form_tracking_0_formsubmit", "Form", "form", "form"),
    ("hover_interaction_tracking", "Hover", "hover", "hover"),
    ("video_play_pause_tracking", "Video", "video", "video"),
]


@pytest.mark.parametrize(
    ("scenario_id", "expected_bucket", "expected_driver", "filter_key"),
    MVP_BUCKET_CASES,
)
def test_mvp_scenario_resolves_bucket_profile(scenario_id, expected_bucket, expected_driver, filter_key):
    profile = get_profile_for_row(
        {
            "scenario_id": scenario_id,
            "interaction_filter_key": filter_key,
        }
    )
    assert profile.coarse_bucket == expected_bucket
    assert profile.proof_driver_key == expected_driver


@pytest.mark.parametrize(
    ("scenario_id", "expected_bucket", "expected_driver", "filter_key"),
    MVP_BUCKET_CASES,
)
@pytest.mark.asyncio
async def test_orchestrator_deploy_and_proof_per_bucket(
    scenario_id,
    expected_bucket,
    expected_driver,
    filter_key,
):
    async def deploy(correlation_id, actions):
        return {"implementation_id": f"impl-{scenario_id}"}

    async def proof_driver(row):
        assert row["proof_driver_key"] == expected_driver
        assert row["coarse_bucket"] == expected_bucket
        return {
            "beacon_count": 2,
            "matched_event_name": True,
            "has_correlation_id": True,
            "samples": ["https://example.com/b/ss/?v1=cid"],
        }

    row = HealRowRequest(
        row_key=f"row::{filter_key}::missing_tracking",
        scenario_id=scenario_id,
        interaction_filter_key=filter_key,
        gap_code=GapCode.MISSING_TRACKING.value,
        source_url="https://example.com",
        expected_contract=_contract(filter_key=filter_key),
    )
    orch = InteractionHealOrchestrator(deploy_fn=deploy)
    result = await orch.execute(
        rows=[row],
        platform=Platform.LAUNCH,
        correlation_id=f"cid-{scenario_id}",
        proof_driver=proof_driver,
    )

    assert result.rows[0].status == "HEALED"
    assert result.rows[0].coarse_bucket == expected_bucket
    assert result.rows[0].proof_driver_key == expected_driver
    assert result.proof_report is not None
    assert result.proof_report.all_pass is True

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from core.interaction.cdp.action_engine import (
    build_action_plan,
    evaluate_actionability,
    synthesize_form_value,
)
from core.interaction.cdp.frame_manager import normalize_frame_tree
from core.interaction.cdp.target_manager import detect_new_targets


def test_evaluate_actionability_rejects_overlay():
    result = evaluate_actionability({"visible": True, "enabled": True, "stable": True, "hit_target_ok": False})
    assert result.allowed is False
    assert result.reason == "overlay_intercept"


def test_build_action_plan_fills_synthetic_email():
    plan = build_action_plan(
        {"selector": "input[type=email]", "input_type": "email"},
        action="fill",
    )
    assert plan["action"] == "fill"
    assert plan["value"] == "test@example.com"
    assert plan["actionability"]["allowed"] is True
    assert synthesize_form_value({"input_type": "search"}) == "analytics test"


@pytest.mark.asyncio
async def test_execute_cdp_action_uses_runtime_click():
    from unittest.mock import AsyncMock, MagicMock, patch

    from core.interaction.cdp.action_engine import execute_cdp_action

    tab = MagicMock()
    plan = {
        "action": "click",
        "target_selector": "button.cta",
        "timeout_seconds": 5,
        "actionability": {"allowed": True, "reason": ""},
    }
    with patch(
        "core.audit.cdp_slice.runtime.click_selector",
        new_callable=AsyncMock,
        return_value=True,
    ) as mock_click:
        result = await execute_cdp_action(tab, plan, page_url="https://example.com", skip_actionability_probe=True)
    assert result["ok"] is True
    assert result["attempted"] is True
    mock_click.assert_awaited_once()


@pytest.mark.asyncio
async def test_execute_cdp_action_respects_static_actionability_block():
    from core.interaction.cdp.action_engine import execute_cdp_action

    result = await execute_cdp_action(
        MagicMock(),
        {
            "action": "click",
            "target_selector": "button.x",
            "actionability": {"allowed": False, "reason": "overlay_intercept"},
        },
        skip_actionability_probe=True,
    )
    assert result["ok"] is False
    assert result["reason"] == "overlay_intercept"
    assert result["attempted"] is False


def test_target_and_frame_helpers_capture_deltas_and_limitations():
    targets = detect_new_targets(
        [{"target_id": "a"}],
        [{"target_id": "a"}, {"target_id": "b", "url": "https://example.com/new"}],
    )
    frames = normalize_frame_tree(
        [
            {"frame_id": "root", "url": "https://example.com", "accessible": True, "path": []},
            {"frame_id": "ad", "url": "https://ads.example.com", "accessible": False, "reason": "cross_origin"},
        ]
    )
    assert targets["popup_opened"] is True
    assert targets["new_target_count"] == 1
    assert frames["accessible_frames"][0]["frame_id"] == "root"
    assert frames["limitations"][0]["reason"] == "cross_origin"

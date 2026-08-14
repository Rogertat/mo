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


def test_handle_post_click_targets_marks_attach_pending():
    from core.interaction.cdp.target_manager import handle_post_click_targets

    delta = handle_post_click_targets(
        [{"target_id": "a"}],
        [{"target_id": "a"}, {"target_id": "popup-1", "url": "https://example.com/modal"}],
    )
    assert delta["attach_recommended"] is True
    assert delta["attach_status"] == "pending_supervisor_wire"
    assert delta["new_target_count"] == 1


@pytest.mark.asyncio
async def test_capture_and_detect_new_targets_helper():
    from core.interaction.cdp.target_manager import capture_and_detect_new_targets

    state = {"n": 0}

    async def list_targets():
        state["n"] += 1
        if state["n"] == 1:
            return [{"target_id": "main"}]
        return [{"target_id": "main"}, {"target_id": "new"}]

    async def action():
        return {"ok": True}

    result, delta = await capture_and_detect_new_targets(
        list_targets=list_targets,
        action_coro=action(),
    )
    assert result["ok"] is True
    assert delta["popup_opened"] is True


@pytest.mark.asyncio
async def test_execute_cdp_click_nav_records_target_delta():
    from unittest.mock import AsyncMock, MagicMock, patch

    from core.interaction.cdp.action_engine import execute_cdp_action

    tab = MagicMock()
    snapshots = [
        [{"target_id": "t1"}],
        [{"target_id": "t1"}, {"target_id": "t2", "url": "https://example.com/x"}],
    ]

    async def list_targets():
        return snapshots.pop(0)

    plan = {
        "action": "click_nav",
        "target_selector": "a.nav",
        "timeout_seconds": 5,
        "actionability": {"allowed": True, "reason": ""},
    }
    with patch(
        "core.audit.cdp_slice.runtime.click_selector",
        new_callable=AsyncMock,
        return_value=True,
    ), patch(
        "core.audit.cdp_slice.runtime.restore_url_if_needed",
        new_callable=AsyncMock,
    ):
        result = await execute_cdp_action(
            tab,
            plan,
            page_url="https://example.com",
            skip_actionability_probe=True,
            list_targets=list_targets,
        )
    assert result["ok"] is True
    assert result["target_delta"]["popup_opened"] is True
    assert result["target_delta"]["attach_status"] == "pending_supervisor_wire"

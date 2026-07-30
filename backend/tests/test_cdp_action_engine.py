from __future__ import annotations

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

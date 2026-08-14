"""Release 7A — AEP Tier-2 correct_firing fail-safe gate."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.preview import build_aep_heal_preview, plan_fingerprint
from core.heal.aep.tier2_policy import (
    apply_aep_tier2_gate,
    aep_tier2_correction_available,
    is_tier2_correct_firing_fix,
)
from core.platform.aep_websdk.tags_client import MockTagsClient, RealTagsClient


class _LiveStubClient:
    mode = "live"


def test_tier2_fix_detection():
    assert is_tier2_correct_firing_fix({"fix_type": "correct_firing"}) is True
    assert is_tier2_correct_firing_fix({"fix_tier": "correct_firing"}) is True
    assert is_tier2_correct_firing_fix({"fix_type": "add_rule"}) is False


def test_live_tier2_blocked_by_default(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    assert aep_tier2_correction_available(tags_client=_LiveStubClient()) is False


def test_mock_client_allows_simulated_tier2(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    assert aep_tier2_correction_available(tags_client=MockTagsClient()) is True


def test_apply_gate_moves_tier2_to_manual_fixes(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    raw = build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    assert any(is_tier2_correct_firing_fix(f) for f in raw["fixes"])

    gated = apply_aep_tier2_gate(raw)
    assert gated["fixes"] == []
    assert len(gated["manual_fixes"]) == 1
    assert gated["manual_fixes"][0]["manual_fix_required"] is True
    assert gated["tier2_gate"]["manual_fix_count"] == 1


def test_gated_plan_fingerprint_excludes_manual_tier2(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    raw = build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    gated = apply_aep_tier2_gate(raw)
    assert plan_fingerprint(gated) != plan_fingerprint(raw)


@pytest.mark.asyncio
async def test_preview_shows_manual_fix_required_for_live_tier2(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    plan = apply_aep_tier2_gate(
        build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    )
    preview = await build_aep_heal_preview(MockTagsClient(), heal_plan=plan, property_id="PR1")
    assert preview["nothing_to_do"] is True
    assert preview["rules"][0]["action"] == "manual_fix_required"
    assert "Manual fix required" in preview["rules"][0]["summary"]
    assert "Adjust the existing rule" not in preview["rules"][0]["summary"]


@pytest.mark.asyncio
async def test_preview_marks_simulated_tier2_when_mock_available(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    raw = build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    gated = apply_aep_tier2_gate(raw, tags_client=MockTagsClient())
    preview = await build_aep_heal_preview(MockTagsClient(), heal_plan=gated, property_id="PR1")
    assert preview["rules"][0]["action"] == "correct_existing_rule"
    assert preview["rules"][0].get("simulated") is True
    assert preview["rules"][0]["summary"].startswith("[Simulated]")


@pytest.mark.asyncio
async def test_live_real_tags_client_requires_flag(monkeypatch):
    monkeypatch.delenv("AEP_LIVE_CORRECTION_ENABLED", raising=False)
    client = RealTagsClient(service=object(), access_token="tok", credentials=object())
    with pytest.raises(NotImplementedError, match="disabled"):
        await client.correct_firing_rule("PR1", "Rule A", "dedupe")


@pytest.mark.asyncio
async def test_live_real_tags_client_delegates_when_flag_on(monkeypatch):
    monkeypatch.setenv("AEP_LIVE_CORRECTION_ENABLED", "true")
    mock_correct = AsyncMock(return_value={"rule_id": "RL1", "applied": True, "correction": "dedupe"})
    monkeypatch.setattr(
        "core.heal.aep.tier2_correction.correct_aep_firing_rule",
        mock_correct,
    )
    client = RealTagsClient(service=object(), access_token="tok", credentials=object())
    result = await client.correct_firing_rule("PR1", "Rule A", "dedupe")
    assert result["rule_id"] == "RL1"
    mock_correct.assert_awaited_once()

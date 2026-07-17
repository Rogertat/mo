"""Phase 2 — AEP routed through the generic heal resolver behind the AEP_HEAL_ENABLED flag.

Covers the bridge (services.aep_heal_plan.aep_fix_action_payload) and the flag-gated resolver
seam (services.heal_gap_resolver). The flag defaults OFF, so AEP still raises AEPNotSupported
unless explicitly enabled — the existing AEP tests stay valid.
"""

from __future__ import annotations

import pytest

from core.heal.aep.plan import aep_fix_action_payload
from core.heal.gap_resolver import (
    AEPNotSupported,
    GapCode,
    HealResolutionBlocked,
    Platform,
    ResolveContext,
    resolve_heal_actions,
)
from core.contract.generator import TrackingContract


def _contract(key="button_click", scenario_id=None):
    return TrackingContract(
        interaction_filter_key=key,
        platform="aep_websdk",
        expected_datalayer_push={},
        datalayer_event_name="evt",
        datalayer_root="dataLayer",
        event_trigger_type="click",
        scenario_id=scenario_id,
    )


def _ctx(key="button_click", gap=GapCode.MISSING_TRACKING, scenario_id=None, correlation_id=None):
    return ResolveContext(
        interaction_filter_key=key,
        gap_code=gap,
        expected_contract=_contract(key, scenario_id),
        platform=Platform.AEP,
        correlation_id=correlation_id,
    )


def _enable(monkeypatch, on=True):
    monkeypatch.setattr("core.heal.launch.core.gap_resolver._aep_heal_enabled", lambda: on)


# ------------------------------- bridge (pure) ------------------------------- #
def test_bridge_tier1_button_click():
    p = aep_fix_action_payload("button_click", "missing_tracking")
    assert p is not None
    assert p["recipe_id"] == "aep_button_click_tracking"
    assert p["event_type"] == "web.webinteraction.linkClicks"
    assert p["xdm_path"] and p["rule_name"] and p["data_element_name"]
    assert p["fix_tier"] == "add_rule"


def test_bridge_tier2_is_gap_driven():
    p = aep_fix_action_payload("button_click", "duplicate_tracking")
    assert p["recipe_id"] == "aep_duplicate_events"
    assert p["fix_type"] == "correct_firing"  # deploy-level discriminator
    assert p["correction"] == "dedupe"
    assert p["fix_tier"] == "correct_firing"


def test_bridge_click_family_fans_in():
    for key in ("text_link", "cta", "image_click", "click_phone"):
        assert aep_fix_action_payload(key, "missing_tracking")["recipe_id"] == "aep_button_click_tracking"


def test_bridge_page_load_and_scroll_and_hover():
    assert aep_fix_action_payload("page_load", "missing_tracking")["recipe_id"] == "aep_page_view"
    assert aep_fix_action_payload("infinite_scroll", "missing_field")["recipe_id"] == "aep_infinite_scroll"
    assert aep_fix_action_payload("sticky_scroll", "missing_tracking")["recipe_id"] == "aep_sticky_scroll"
    assert aep_fix_action_payload("scroll_reveal_animation", "missing_tracking")["recipe_id"] == "aep_scroll_reveal"
    assert aep_fix_action_payload("horizontal_scroll", "missing_tracking")["recipe_id"] == "aep_horizontal_scroll"
    assert aep_fix_action_payload("parallax_scroll", "missing_tracking")["recipe_id"] == "aep_parallax_scroll"
    assert aep_fix_action_payload("hover_dropdown", "wrong_event")["recipe_id"] == "aep_hover_tracking"


def test_bridge_scenario_id_takes_precedence_over_filter_key():
    # gap is not Tier-2, so a recognised scenario_id wins over the filter_key map.
    p = aep_fix_action_payload("button_click", "missing_tracking", scenario_id="aep_internal_search_classified")
    assert p["recipe_id"] == "aep_internal_search_classified"


def test_bridge_no_recipe_returns_none():
    assert aep_fix_action_payload("totally_unknown_xyz", "missing_tracking") is None
    assert aep_fix_action_payload(None, "missing_tracking") is None
    # Infrastructure signals are diagnosis-only -> no rule fix.
    assert aep_fix_action_payload("aep_alloy_launch", "missing_tracking") is None


def test_bridge_correlation_id_passthrough():
    assert aep_fix_action_payload("button_click", "missing_tracking", correlation_id="heal-9")["correlation_id"] == "heal-9"


# --------------------------- resolver seam (flag) --------------------------- #
def test_resolver_aep_blocked_when_flag_off(monkeypatch):
    _enable(monkeypatch, on=False)
    with pytest.raises(AEPNotSupported):
        resolve_heal_actions(_ctx("button_click", GapCode.MISSING_TRACKING))


def test_resolver_aep_emits_real_action_when_flag_on(monkeypatch):
    _enable(monkeypatch)
    actions = resolve_heal_actions(_ctx("button_click", GapCode.MISSING_TRACKING))
    assert len(actions) == 1
    a = actions[0]
    assert a.action_type == "aep_rule"
    assert a.payload["recipe_id"] == "aep_button_click_tracking"
    assert a.payload["event_type"] == "web.webinteraction.linkClicks"
    assert a.payload["fix_tier"] == "add_rule"
    assert a.payload.get("correlation_id")  # set by resolve_heal_actions
    assert a.rollback_token  # set by resolve_heal_actions
    assert a.requires_site_change is False


def test_resolver_aep_tier2_when_flag_on(monkeypatch):
    _enable(monkeypatch)
    actions = resolve_heal_actions(_ctx("button_click", GapCode.DUPLICATE_TRACKING))
    assert actions[0].payload["recipe_id"] == "aep_duplicate_events"
    assert actions[0].payload["fix_type"] == "correct_firing"


def test_resolver_aep_no_recipe_blocks_when_flag_on(monkeypatch):
    _enable(monkeypatch)
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_ctx("totally_unknown_xyz", GapCode.MISSING_TRACKING))


def test_resolver_aep_universal_block_guards_still_apply_when_flag_on(monkeypatch):
    _enable(monkeypatch)
    # unclassified / no_blueprint are blocked for AEP exactly like LAUNCH/GTM.
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_ctx("button_click", GapCode.UNCLASSIFIED_ELEMENT))
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_ctx("button_click", GapCode.NO_BLUEPRINT))


def test_resolver_uses_scenario_hint_from_contract(monkeypatch):
    _enable(monkeypatch)
    ctx = _ctx("button_click", GapCode.MISSING_TRACKING, scenario_id="aep_page_view")
    actions = resolve_heal_actions(ctx)
    assert actions[0].payload["recipe_id"] == "aep_page_view"


# ------------------------------- env flag ------------------------------- #
def test_env_aep_heal_enabled_default_off(monkeypatch):
    from env_defaults import env_aep_heal_enabled

    monkeypatch.delenv("AEP_HEAL_ENABLED", raising=False)
    assert env_aep_heal_enabled() is False
    monkeypatch.setenv("AEP_HEAL_ENABLED", "true")
    assert env_aep_heal_enabled() is True

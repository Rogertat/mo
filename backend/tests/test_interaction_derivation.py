"""Phase 3 — single source of truth for coarse interaction derivation."""

from __future__ import annotations

import pytest

from core.audit.interaction_timeline import _scenario_timeline_type
from core.contract.goal_generator_from_observed import _infer_interaction_filter_key
from core.heal.launch.core.scenario_registry import derive_interaction_type
from core.interaction.derivation import (
    COARSE_TO_FILTER_KEY,
    COARSE_TO_TIMELINE_TYPE,
    _FILTER_KEY_TO_COARSE,
    derive_coarse_interaction,
    scenario_hint_filter_key,
)


def test_click_beats_hover_in_mixed_category():
    assert derive_coarse_interaction(category="CTA hover menu click") == "Click"
    assert derive_interaction_type({"category": "CTA hover menu click", "scenario_id": ""}) == "Click"
    assert _infer_interaction_filter_key({"category": "CTA hover menu click", "scenario_id": ""}) == "cta"
    assert _scenario_timeline_type({"category": "CTA hover menu click", "scenario_id": ""}) == "cta_click"


def test_pure_hover_category_is_hover():
    assert derive_coarse_interaction(category="Hover menu open") == "Hover"
    assert derive_interaction_type({"category": "Hover menu open", "scenario_id": ""}) == "Hover"
    assert _infer_interaction_filter_key({"category": "Hover menu open", "scenario_id": ""}) == "hover"
    assert _scenario_timeline_type({"category": "Hover menu open", "scenario_id": ""}) == "hover"


def test_scenario_hint_prefix_only():
    assert scenario_hint_filter_key("hover_dropdown_tracking") == "hover"
    # Substring-only must NOT match.
    assert scenario_hint_filter_key("product_hover_promo") is None
    inferred = _infer_interaction_filter_key({"scenario_id": "product_hover_promo", "category": ""})
    assert inferred != "hover"


def test_form_search_video_scroll_precedence_unchanged():
    assert derive_coarse_interaction(category="Form submit") == "Form"
    assert derive_coarse_interaction(category="Site search box") == "Search"
    assert derive_coarse_interaction(category="Video play") == "Video"
    assert derive_coarse_interaction(category="Scroll depth 50") == "Scroll"
    assert derive_coarse_interaction(category="Form click submit") == "Form"


def test_word_boundary_no_false_form():
    assert derive_coarse_interaction(category="performance metrics") == "Page Load"
    assert derive_coarse_interaction(category="information architecture") == "Page Load"


def test_filter_key_short_circuits():
    assert derive_coarse_interaction(filter_key="button_click") == "Click"
    assert derive_coarse_interaction(filter_key="hover_dropdown") == "Hover"
    assert derive_coarse_interaction(filter_key="form") == "Form"


def _goal_to_coarse(filter_key: str) -> str:
    return _FILTER_KEY_TO_COARSE.get(filter_key, COARSE_TO_FILTER_KEY.get(filter_key, filter_key))


def _timeline_to_coarse(timeline_type: str) -> str:
    inverse = {v: k for k, v in COARSE_TO_TIMELINE_TYPE.items()}
    return inverse.get(timeline_type, timeline_type)


_PARITY_CASES = [
    {"category": "Form tracking", "scenario_id": ""},
    {"category": "Scroll depth", "scenario_id": ""},
    {"category": "Internal search", "scenario_id": ""},
    {"category": "Video engagement", "scenario_id": ""},
    {"category": "CTA click", "scenario_id": ""},
    {"category": "Button interaction", "scenario_id": ""},
    {"category": "Hover menu", "scenario_id": ""},
    {"category": "CTA hover menu click", "scenario_id": ""},
    {"category": "Page Load", "scenario_id": ""},
    {"category": "Hover + CTA click", "scenario_id": ""},
    {"category": "menu hover only", "scenario_id": ""},
    {"category": "card click listing", "scenario_id": ""},
    {"category": "search", "scenario_id": ""},
    {"category": "scroll", "scenario_id": ""},
    {"category": "form", "scenario_id": ""},
    {"category": "video", "scenario_id": ""},
    {"category": "hover", "scenario_id": ""},
    {"category": "cta", "scenario_id": ""},
    {"category": "button", "scenario_id": ""},
    {"category": "interaction", "scenario_id": ""},
    {"category": "click", "scenario_id": ""},
    {"category": "Page load baseline", "scenario_id": ""},
    {"category": "", "scenario_id": "hover_dropdown_open"},
    {"category": "", "scenario_id": "product_hover_promo"},
    {"category": "", "scenario_id": "button_tracking_missing"},
    {"category": "", "scenario_id": "scroll_depth_25"},
    {"category": "", "scenario_id": "form_tracking_submit"},
    {"category": "", "scenario_id": "adobe_page_view_home"},
    {"category": "", "scenario_id": "site_search_box"},
    {"category": "", "scenario_id": "", "interaction_filter_key": "text_link"},
]


@pytest.mark.parametrize(
    "case",
    _PARITY_CASES,
    ids=lambda c: f"{c.get('scenario_id') or '-'}|{c.get('category') or c.get('interaction_filter_key') or '-'}",
)
def test_parity_across_subsystems(case):
    """Heal / goal / timeline adapters agree on the canonical coarse label."""
    category = case.get("category") or ""
    scenario_id = case.get("scenario_id") or ""
    filter_key = case.get("interaction_filter_key") or ""
    row = {"category": category, "scenario_id": scenario_id}
    if filter_key:
        row["interaction_filter_key"] = filter_key

    expected = derive_coarse_interaction(
        category=category, scenario_id=scenario_id, filter_key=filter_key
    )
    registry = derive_interaction_type(row)
    goal = _infer_interaction_filter_key(row)
    timeline = _scenario_timeline_type(row)

    assert registry == expected
    assert _goal_to_coarse(goal) == expected
    assert _timeline_to_coarse(timeline) == expected

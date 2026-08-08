"""Canonical coarse interaction derivation (Click before Hover).

Single source of truth for heal / goal-generator / timeline classification.
Token matching uses word boundaries — not bare substring search.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple


LABEL_PAGE_LOAD = "Page Load"

COARSE_PRECEDENCE = ("Form", "Search", "Video", "Scroll", "Click", "Hover", LABEL_PAGE_LOAD)

# Scenario id prefixes → interaction_filter_key (prefix match only).
SCENARIO_FILTER_HINTS: Tuple[Tuple[str, str], ...] = (
    ("adobe_page_view", "page_load"),
    ("aep_page_view", "page_load"),
    ("ga4_page_view_coverage", "page_load"),
    ("form_tracking_", "form"),
    ("scroll_depth", "scroll"),
    ("click_to_phone", "click_phone"),
    ("click_to_whatsapp", "click_whatsapp"),
    ("click_to_top", "click_to_top"),
    ("button_tracking", "cta"),
    ("button_click", "cta"),
    ("internal_search", "search"),
    ("site_search", "search"),
    ("hover_", "hover"),
)

_CLICK_TOKENS = frozenset({"click", "cta", "button", "interaction"})
_HOVER_TOKENS = frozenset({"hover"})

_FILTER_KEY_TO_COARSE = {
    "form": "Form",
    "search": "Search",
    "video": "Video",
    "scroll": "Scroll",
    "hover": "Hover",
    "hover_dropdown": "Hover",
    "dropdown": "Hover",
    "cta": "Click",
    "button_click": "Click",
    "card_click": "Click",
    "text_link": "Click",
    "image_click": "Click",
    "click_phone": "Click",
    "click_whatsapp": "Click",
    "click_to_top": "Click",
    "page_load": LABEL_PAGE_LOAD,
}

COARSE_TO_FILTER_KEY = {
    "Form": "form",
    "Search": "search",
    "Video": "video",
    "Scroll": "scroll",
    "Click": "cta",
    "Hover": "hover",
    LABEL_PAGE_LOAD: "page_load",
}

COARSE_TO_TIMELINE_TYPE = {
    "Form": "form_interaction",
    "Search": "search",
    "Video": "video",
    "Scroll": "scroll",
    "Click": "cta_click",
    "Hover": "hover",
    LABEL_PAGE_LOAD: "page_load",
}

_TOKEN_SPLIT_RE = re.compile(r"[\s\"'./\\|:_+\-–,;()\[\]{}]+")


def _tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_SPLIT_RE.split(str(text or "").lower()) if t}


def _has_any_token(text: str, needles: frozenset[str] | set[str]) -> bool:
    return bool(_tokens(text) & set(needles))


def scenario_hint_filter_key(scenario_id: str) -> Optional[str]:
    """Map scenario_id → filter key via **prefix** match only (no substring)."""
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return None
    for prefix, filter_key in SCENARIO_FILTER_HINTS:
        if sid.startswith(prefix):
            return filter_key
    return None


def derive_coarse_interaction(
    category: str = "",
    scenario_id: str = "",
    filter_key: str = "",
) -> str:
    """Derive a coarse interaction label from category / scenario / filter key.

    Precedence: Form → Search → Video → Scroll → Click → Hover → Page Load.
    Click beats Hover when both appear (measured action is the click).

    Category drives token rules. Scenario ids contribute only via prefix hints
    (and page_load / page_view id patterns) — never via embedded token segments
    like ``product_hover_promo``.
    """
    fk = str(filter_key or "").strip().lower()
    if fk:
        mapped = _FILTER_KEY_TO_COARSE.get(fk)
        if mapped:
            return mapped

    hint = scenario_hint_filter_key(scenario_id)
    if hint:
        mapped = _FILTER_KEY_TO_COARSE.get(hint)
        if mapped:
            return mapped

    category_l = str(category or "").strip().lower()
    scenario_l = str(scenario_id or "").strip().lower()

    if _has_any_token(category_l, frozenset({"form"})):
        return "Form"
    if _has_any_token(category_l, frozenset({"search"})):
        return "Search"
    if _has_any_token(category_l, frozenset({"video"})):
        return "Video"
    if _has_any_token(category_l, frozenset({"scroll"})):
        return "Scroll"

    has_click = _has_any_token(category_l, _CLICK_TOKENS)
    has_hover = _has_any_token(category_l, _HOVER_TOKENS)
    if has_click:
        return "Click"
    if has_hover:
        return "Hover"

    if _has_any_token(category_l, frozenset({"pageload"})) or "page load" in category_l:
        return LABEL_PAGE_LOAD
    if "page_load" in scenario_l or "page_view" in scenario_l:
        return LABEL_PAGE_LOAD

    return LABEL_PAGE_LOAD


def coarse_to_timeline_type(coarse: str) -> str:
    return COARSE_TO_TIMELINE_TYPE.get(str(coarse or ""), "interaction")


def coarse_to_filter_key(coarse: str) -> str:
    return COARSE_TO_FILTER_KEY.get(str(coarse or ""), "cta")

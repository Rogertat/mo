"""Classify discovered element facts into interaction_filter_key."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from services.audit_interaction_filter_service import get_audit_interaction_filters


def classify_interaction(
    element_metadata: Dict[str, Any],
    *,
    session=None,
    classification_cache=None,
) -> Tuple[Optional[str], float, Dict[str, Any]]:
    """
    Return (interaction_filter_key, confidence, signals).

    Uses the same resolver priority as audit scenario classification.
    Does not apply default_click_filter_key — unresolved stays null.
    """
    meta = dict(element_metadata or {})
    signals: Dict[str, Any] = {"inputs": dict(meta)}

    interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
    if interaction_kind == "form":
        signals["rule"] = "interaction_kind:form"
        return "form", 0.9, signals
    if interaction_kind == "search":
        signals["rule"] = "interaction_kind:search"
        return "search", 0.9, signals
    _HOVER_SCROLL_KINDS = {
        "hover_animation",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
        "image_click",
    }
    if interaction_kind in _HOVER_SCROLL_KINDS:
        signals["rule"] = "interaction_kind_filter_key"
        return interaction_kind, 0.92, signals

    filters = get_audit_interaction_filters(session)
    if classification_cache is not None:
        resolved = classification_cache.resolve(filters, "", meta)
    else:
        resolved = filters.resolve_filter_key("", meta)
    if resolved:
        if meta.get("link_kind"):
            signals["rule"] = "link_kind_filter_key"
            return resolved, 0.98, signals
        if meta.get("interaction_kind"):
            signals["rule"] = "interaction_kind_filter_key"
            return resolved, 0.95, signals
        placement = str(meta.get("placement_id") or "").strip().lower()
        nav_role = str(meta.get("nav_role") or "").strip().lower()
        if placement and nav_role == "logo_home":
            signals["rule"] = "logo_home_rule"
            return resolved, 0.92, signals
        if placement:
            signals["rule"] = "placement_filter_key"
            return resolved, 0.85, signals
        signals["rule"] = "resolver"
        return resolved, 0.8, signals

    signals["reason"] = "no_matching_rule"
    return None, 0.0, signals

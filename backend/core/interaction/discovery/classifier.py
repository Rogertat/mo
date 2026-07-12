"""Classify discovered element facts into interaction_filter_key."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from core.interaction.discovery.gtm_click_segregation import classify_gtm_click_interaction
from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key


def classify_interaction(
    element_metadata: Dict[str, Any],
    *,
    session=None,
    classification_cache=None,
) -> Tuple[Optional[str], float, Dict[str, Any]]:
    """
    Return (interaction_filter_key, confidence, signals).

    Uses registry mappings first, then GTM click segregation heuristics for
    unclassified click-shaped elements (tag, URL, CSS class, placement).
    """
    # Lazy import avoids circular: audit.__init__ → orchestrator → discovery_engine → classifier.
    from core.audit.interaction_filter_service import get_audit_interaction_filters
    from core.interaction.discovery.gtm_click_segregation import (
        _class_haystack,
        class_has_dropdown_pattern,
        class_has_logo_pattern,
        class_has_search_pattern,
    )

    meta = dict(element_metadata or {})
    signals: Dict[str, Any] = {"inputs": dict(meta)}

    class_blob = _class_haystack(meta)
    nav_role = str(meta.get("nav_role") or "").strip().lower()
    interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
    aria_haspopup = str(
        meta.get("aria_haspopup") or meta.get("aria-haspopup") or ""
    ).strip().lower()

    # search_* / search-* / *_search / *-search → search (not button_click).
    if interaction_kind == "search" or class_has_search_pattern(class_blob):
        signals["rule"] = "search_class"
        return "search", 0.96, signals

    # dropdown / *_dropdown_* / nav-dropdown-toggle / aria-haspopup → hover_dropdown.
    if (
        interaction_kind in {"hover_dropdown", "dropdown"}
        or class_has_dropdown_pattern(class_blob)
        or aria_haspopup in {"true", "menu", "listbox"}
    ):
        signals["rule"] = "dropdown_class"
        return "hover_dropdown", 0.96, signals

    # logo_* / logo-* / *_logo / *-logo (or logo segment) → logo_home.
    if nav_role == "logo_home" or class_has_logo_pattern(class_blob):
        signals["rule"] = "logo_class"
        return "logo_home", 0.96, signals

    filters = get_audit_interaction_filters(session)
    if classification_cache is not None:
        resolved = classification_cache.resolve(filters, "", meta)
    else:
        resolved = filters.resolve_filter_key("", meta)
    if resolved:
        resolved = normalize_legacy_click_filter_key(resolved)
        if meta.get("link_kind"):
            signals["rule"] = "link_kind_filter_key"
            return resolved, 0.98, signals
        if meta.get("interaction_kind"):
            signals["rule"] = "interaction_kind_filter_key"
            return resolved, 0.95, signals
        placement = str(meta.get("placement_id") or "").strip().lower()
        if placement and nav_role == "logo_home":
            signals["rule"] = "logo_home_rule"
            return resolved, 0.92, signals
        if placement:
            signals["rule"] = "placement_filter_key"
            return resolved, 0.85, signals
        signals["rule"] = "resolver"
        return resolved, 0.8, signals

    segregated, confidence, seg_signals = classify_gtm_click_interaction(meta)
    if segregated:
        signals.update(seg_signals)
        return segregated, confidence, signals

    signals["reason"] = "no_matching_rule"
    return None, 0.0, signals

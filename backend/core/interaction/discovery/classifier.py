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

    meta = dict(element_metadata or {})
    signals: Dict[str, Any] = {"inputs": dict(meta)}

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
        nav_role = str(meta.get("nav_role") or "").strip().lower()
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

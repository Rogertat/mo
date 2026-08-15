"""Classify discovered element facts into interaction_filter_key."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from core.interaction.discovery.gtm_click_segregation import (
    classify_gtm_click_interaction,
    has_click_evidence,
    has_positive_hover_signal,
)
from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key

# Heuristic-only confidence ceiling (registry / explicit kinds stay higher).
_HEURISTIC_CONFIDENCE_CAP = 0.6

_POSITIVE_HOVER_RULES = frozenset(
    {
        "explicit_interaction_kind",
        "interaction_kind_filter_key",
        "hover_dropdown",
    }
)


def should_skip_hover_in_cta_prober(
    filter_key: Optional[str],
    signals: Optional[Dict[str, Any]] = None,
) -> bool:
    """True only when hover came from a positive hover signal (not class-token flip)."""
    key = normalize_legacy_click_filter_key(filter_key) or str(filter_key or "").strip().lower()
    if key not in {"hover_dropdown", "dropdown"}:
        return False
    sig = signals or {}
    if sig.get("positive_hover_signal") is True:
        return True
    rule = str(sig.get("rule") or "").strip().lower()
    if rule in _POSITIVE_HOVER_RULES:
        return True
    # Class-token / aria heuristic flips must stay in CTA scope for auditing.
    return False


def classify_interaction(
    element_metadata: Dict[str, Any],
    *,
    session=None,
    classification_cache=None,
) -> Tuple[Optional[str], float, Dict[str, Any]]:
    """
    Return (interaction_filter_key, confidence, signals).

    Precedence:
    1. Registry resolver (configurable mappings)
    2. Explicit discovery ``interaction_kind`` (search / hover_dropdown / dropdown / …)
    3. Own-class heuristics last (confidence ≤ 0.6)
    4. GTM click segregation fallback
    """
    # Lazy import avoids circular: audit.__init__ → orchestrator → discovery_engine → classifier.
    from core.audit.interaction_filter_service import get_audit_interaction_filters
    from core.interaction.discovery.gtm_click_segregation import (
        _own_class_haystack,
        class_has_dropdown_pattern,
        class_has_logo_pattern,
        class_has_search_pattern,
    )

    meta = dict(element_metadata or {})
    signals: Dict[str, Any] = {"inputs": dict(meta)}

    own_class = _own_class_haystack(meta)
    nav_role = str(meta.get("nav_role") or "").strip().lower()
    interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
    interaction_kind_norm = normalize_legacy_click_filter_key(interaction_kind) or interaction_kind

    # --- 1. Registry resolver first ---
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
            if resolved in {"hover_dropdown", "dropdown"} or interaction_kind_norm in {
                "hover_dropdown",
                "dropdown",
            }:
                signals["positive_hover_signal"] = True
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

    # --- 2. Explicit interaction_kind from discovery ---
    if interaction_kind_norm == "search" or interaction_kind == "search":
        signals["rule"] = "explicit_interaction_kind"
        return "search", 0.95, signals
    if interaction_kind_norm in {"hover_dropdown", "dropdown"}:
        signals["rule"] = "explicit_interaction_kind"
        signals["positive_hover_signal"] = True
        return "hover_dropdown", 0.95, signals
    if interaction_kind_norm and interaction_kind_norm not in {"", "click", "cta"}:
        # Other typed kinds (form, hover_tooltip, infinite_scroll, …) — trust discovery.
        mapped = filters.interaction_kind_filter_key.get(interaction_kind) or filters.interaction_kind_filter_key.get(
            interaction_kind_norm
        )
        if mapped:
            signals["rule"] = "explicit_interaction_kind"
            key = normalize_legacy_click_filter_key(mapped)
            if key in {"hover_dropdown", "dropdown"}:
                signals["positive_hover_signal"] = True
            return key, 0.95, signals
        signals["rule"] = "explicit_interaction_kind"
        return interaction_kind_norm, 0.9, signals

    # --- 3. Own-class heuristics last (demoted confidence) ---
    # search_* — own class only
    if class_has_search_pattern(own_class):
        signals["rule"] = "search_class"
        return "search", _HEURISTIC_CONFIDENCE_CAP, signals

    # dropdown / menu-toggle — own class only; click-evidence needs positive hover
    if class_has_dropdown_pattern(own_class):
        if has_positive_hover_signal(meta) or not has_click_evidence(meta):
            signals["rule"] = "dropdown_class"
            if has_positive_hover_signal(meta):
                signals["positive_hover_signal"] = True
            return "hover_dropdown", _HEURISTIC_CONFIDENCE_CAP, signals
        # Click evidence + dropdown class → do not flip; fall through to segregation.

    # logo — own class / nav_role
    if nav_role == "logo_home" or class_has_logo_pattern(own_class):
        signals["rule"] = "logo_class"
        conf = 0.92 if nav_role == "logo_home" else _HEURISTIC_CONFIDENCE_CAP
        return "logo_home", conf, signals

    # --- 4. Segregation fallback ---
    segregated, confidence, seg_signals = classify_gtm_click_interaction(meta)
    if segregated:
        signals.update(seg_signals)
        return segregated, confidence, signals

    signals["reason"] = "no_matching_rule"
    return None, 0.0, signals

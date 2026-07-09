"""Apply interaction_filter_key to scenario dicts at emit time."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session

from services.audit_interaction_filter_service import get_audit_interaction_filters


_GENERIC_INTERACTION_FILTER_KEYS = frozenset({"button_click", "cta"})


def _merge_interaction_filter_key(
    scenario: Dict[str, Any],
    resolved: Optional[str],
) -> None:
    """Prefer explicit subtype keys; only let generic scenario defaults fill empty rows."""
    existing = str(scenario.get("interaction_filter_key") or "").strip()
    resolved_key = str(resolved or "").strip()
    if not existing:
        scenario["interaction_filter_key"] = resolved_key or None
        return
    if not resolved_key:
        scenario["interaction_filter_key"] = existing
        return
    if existing in _GENERIC_INTERACTION_FILTER_KEYS and resolved_key not in _GENERIC_INTERACTION_FILTER_KEYS:
        scenario["interaction_filter_key"] = resolved_key
        return
    if resolved_key in _GENERIC_INTERACTION_FILTER_KEYS and existing not in _GENERIC_INTERACTION_FILTER_KEYS:
        scenario["interaction_filter_key"] = existing
        return
    scenario["interaction_filter_key"] = existing


def apply_interaction_filter_key(
    scenario: Dict[str, Any],
    session: Optional[Session] = None,
    classification_cache=None,
) -> Dict[str, Any]:
    filters = get_audit_interaction_filters(session)
    element_metadata = scenario.get("element_metadata")
    if not isinstance(element_metadata, dict):
        element_metadata = {}

    scenario_id = str(scenario.get("scenario_id") or "")
    if classification_cache is not None:
        resolved = classification_cache.resolve(filters, scenario_id, element_metadata)
    else:
        resolved = filters.resolve_filter_key(
            scenario_id=scenario_id,
            element_metadata=element_metadata,
        )
    _merge_interaction_filter_key(scenario, resolved)
    return scenario


def apply_interaction_filter_keys(
    scenarios: list[Dict[str, Any]],
    session: Optional[Session] = None,
    classification_cache=None,
) -> list[Dict[str, Any]]:
    filters = get_audit_interaction_filters(session)
    for scenario in scenarios:
        element_metadata = scenario.get("element_metadata")
        if not isinstance(element_metadata, dict):
            element_metadata = {}
        scenario_id = str(scenario.get("scenario_id") or "")
        if classification_cache is not None:
            resolved = classification_cache.resolve(filters, scenario_id, element_metadata)
        else:
            resolved = filters.resolve_filter_key(
                scenario_id=scenario_id,
                element_metadata=element_metadata,
            )
        _merge_interaction_filter_key(scenario, resolved)
    return scenarios

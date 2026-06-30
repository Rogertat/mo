"""Apply interaction_filter_key to scenario dicts at emit time."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session

from services.audit_interaction_filter_service import get_audit_interaction_filters


def _merge_interaction_filter_key(
    scenario: Dict[str, Any],
    resolved: Optional[str],
) -> None:
    """Prefer resolver result; preserve probe/enrich key when resolver returns None."""
    existing = str(scenario.get("interaction_filter_key") or "").strip()
    scenario["interaction_filter_key"] = resolved or existing or None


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

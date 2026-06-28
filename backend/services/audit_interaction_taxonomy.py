"""Apply interaction_filter_key to scenario dicts at emit time."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session

from services.audit_interaction_filter_service import get_audit_interaction_filters


def apply_interaction_filter_key(
    scenario: Dict[str, Any],
    session: Optional[Session] = None,
    classification_cache=None,
) -> Dict[str, Any]:
    filters = get_audit_interaction_filters(session)
    element_metadata = scenario.get("element_metadata")
    if not isinstance(element_metadata, dict):
        element_metadata = {}

    if classification_cache is not None:
        scenario["interaction_filter_key"] = classification_cache.resolve(
            filters,
            str(scenario.get("scenario_id") or ""),
            element_metadata,
        )
    else:
        scenario["interaction_filter_key"] = filters.resolve_filter_key(
            scenario_id=str(scenario.get("scenario_id") or ""),
            element_metadata=element_metadata,
        )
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
        if classification_cache is not None:
            scenario["interaction_filter_key"] = classification_cache.resolve(
                filters,
                str(scenario.get("scenario_id") or ""),
                element_metadata,
            )
        else:
            scenario["interaction_filter_key"] = filters.resolve_filter_key(
                scenario_id=str(scenario.get("scenario_id") or ""),
                element_metadata=element_metadata,
            )
    return scenarios

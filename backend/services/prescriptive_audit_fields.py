"""Serialize prescriptive audit fields on scenario rows (stored in element_metadata JSON)."""

from __future__ import annotations

from typing import Any, Dict, Optional

PRESCRIPTIVE_METADATA_KEYS = (
    "gap_code",
    "expected_contract",
    "observed_contract",
    "prescriptive_mode",
    "gap_details",
)


def merge_prescriptive_element_metadata(scenario_data: Dict[str, Any]) -> Dict[str, Any]:
    """Fold top-level prescriptive fields into element_metadata for DB persistence."""
    meta = dict(scenario_data.get("element_metadata") or {})
    for key in PRESCRIPTIVE_METADATA_KEYS:
        value = scenario_data.get(key)
        if value is not None:
            meta[key] = value
    return meta


def read_prescriptive_field(
    element_metadata: Optional[Dict[str, Any]],
    field_name: str,
) -> Any:
    if not isinstance(element_metadata, dict):
        return None
    return element_metadata.get(field_name)


def enrich_scenario_api_dict(scenario_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Promote prescriptive fields from element_metadata to top-level API keys."""
    meta = scenario_dict.get("element_metadata")
    if not isinstance(meta, dict):
        return scenario_dict
    enriched = dict(scenario_dict)
    for key in PRESCRIPTIVE_METADATA_KEYS:
        if enriched.get(key) is None and meta.get(key) is not None:
            enriched[key] = meta.get(key)
    return enriched

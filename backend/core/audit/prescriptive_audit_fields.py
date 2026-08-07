"""Serialize prescriptive audit fields on scenario rows (stored in element_metadata JSON)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from core.audit.interaction_taxonomy import apply_interaction_filter_key

PRESCRIPTIVE_METADATA_KEYS = (
    "gap_code",
    "expected_contract",
    "observed_contract",
    "contract_provenance",
    "prescriptive_mode",
    "gap_details",
    "detected_interaction_filter_key",
    "runtime_interaction_filter_key",
    "final_interaction_filter_key",
    "classification_source",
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


def prepare_scenario_db_kwargs(
    scenario_data: Dict[str, Any],
    *,
    fallback_source_url: str = "",
) -> Dict[str, Any]:
    """Normalize an engine scenario dict into AnalyticsPresenceScenarioDB kwargs.

    Shared by final audit save and per-URL live persistence during multi-URL crawls
    so both paths persist identical columns (interaction_filter_key, element_metadata,
    category, ui_details, etc.).

    ``interaction_filter_key`` is resolved at write time via taxonomy/mappings when
    the engine row did not already set one — callers must not soft-fill on read.
    """
    row = dict(scenario_data or {})
    apply_interaction_filter_key(row)

    details = row.get("details", "") or ""
    recommendation = row.get("recommendation", "") or ""
    evidence = row.get("evidence", []) or []
    row_source_url = str(row.get("source_url", "") or fallback_source_url or "").strip()

    truncated_evidence: list = []
    if row_source_url:
        truncated_evidence.append(f"__METADATA_SOURCE_URL__:{row_source_url}__")
    if isinstance(evidence, list):
        for item in evidence:
            if isinstance(item, str) and len(item) > 2000:
                truncated_evidence.append(item[:1997] + "...")
            else:
                truncated_evidence.append(item)

    if len(details) > 1000:
        details = details[:997] + "..."
    if len(recommendation) > 1000:
        recommendation = recommendation[:997] + "..."

    try:
        merged_meta = merge_prescriptive_element_metadata(row)
        element_metadata = merged_meta or None
    except Exception:
        raw_meta = row.get("element_metadata")
        element_metadata = raw_meta if isinstance(raw_meta, dict) else None

    filter_key = row.get("interaction_filter_key")
    if filter_key is not None:
        filter_key = str(filter_key).strip()[:32] or None

    return {
        "scenario_id": row.get("scenario_id", ""),
        "scenario_title": row.get("scenario_title", ""),
        "status": row.get("status", "UNKNOWN"),
        "evidence": truncated_evidence,
        "details": details,
        "recommendation": recommendation,
        "source_url": row_source_url or None,
        "interaction_filter_key": filter_key,
        "category": row.get("category"),
        "ui_details": row.get("ui_details"),
        "element_metadata": element_metadata,
    }

"""GTM surgical scope helpers — map scenario/row identifiers to event_names."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence


def event_names_from_heal_rows(
    heal_rows: Sequence[Any],
    *,
    scenario_ids: Optional[Sequence[str]] = None,
    row_keys: Optional[Sequence[str]] = None,
) -> List[str]:
    """Collect GA4/dataLayer event names for rows matching scenario/row filters."""
    scenario_filter = {
        str(s).strip() for s in (scenario_ids or []) if str(s).strip()
    }
    row_filter = {str(k).strip() for k in (row_keys or []) if str(k).strip()}
    names: List[str] = []
    seen = set()
    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        scenario_id = str(row.get("scenario_id") or "").strip()
        row_key = str(row.get("row_key") or row.get("storage_key") or "").strip()
        if scenario_filter or row_filter:
            matched = (scenario_id in scenario_filter) or (row_key in row_filter)
            if not matched:
                continue
        event_name = ""
        expected = row.get("expected_contract")
        if isinstance(expected, dict):
            event_name = str(
                expected.get("datalayer_event_name")
                or expected.get("event_name")
                or ""
            ).strip()
        if not event_name:
            event_name = str(
                row.get("datalayer_event_name") or row.get("event_name") or ""
            ).strip()
        key = event_name.lower()
        if event_name and key not in seen:
            seen.add(key)
            names.append(event_name)
    return names


def resolve_gtm_rollback_event_names(
    *,
    event_names: Optional[Sequence[str]] = None,
    scenario_ids: Optional[Sequence[str]] = None,
    row_keys: Optional[Sequence[str]] = None,
    manifest: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Prefer explicit event_names; else map scenario/row scope via heal_context."""
    explicit = [str(e).strip() for e in (event_names or []) if str(e).strip()]
    if explicit:
        return explicit
    manifest = manifest if isinstance(manifest, dict) else {}
    heal_context = (
        manifest.get("heal_context")
        if isinstance(manifest.get("heal_context"), dict)
        else {}
    )
    if not scenario_ids:
        scenario_ids = list(heal_context.get("scenario_ids") or [])
    if not row_keys:
        row_keys = list(heal_context.get("row_keys") or [])
    heal_rows = heal_context.get("heal_rows") or []
    if not isinstance(heal_rows, list):
        heal_rows = []
    mapped = event_names_from_heal_rows(
        heal_rows,
        scenario_ids=scenario_ids,
        row_keys=row_keys,
    )
    if mapped:
        return mapped
    # Manifest-level catalog as last resort when scenarios were requested but
    # heal_rows lack event metadata — empty means "no surgical targets".
    if scenario_ids or row_keys:
        return []
    catalog = manifest.get("event_names") or heal_context.get("event_names") or []
    return [str(e).strip() for e in catalog if str(e).strip()]


__all__ = [
    "event_names_from_heal_rows",
    "resolve_gtm_rollback_event_names",
]

"""Platform capability matrix for interaction subtypes per audit type."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from core.audit_interaction_filter_service import get_audit_interaction_filters
from core.platform.ids import CANONICAL_PLATFORM_IDS, normalize_platform_id

VALID_AUDIT_TYPES = CANONICAL_PLATFORM_IDS

# Kept for callers/tests that still reference the local alias table; normalization
# delegates to core.platform.ids (Step 2.0 wrap — do not delete until Step 2.8).
_AUDIT_TYPE_ALIASES = {
    "adobe_launch": "launch",
    "adobe": "launch",
    "aep": "aep_websdk",
    "websdk": "aep_websdk",
}

INFRASTRUCTURE_ENGINE_GATE = "infrastructure_audit"
_PLANNED_ENGINE_GATES = frozenset({"", "planned", "none"})
_PLANNED_EXECUTION_PROFILES = frozenset({"", "planned", "none"})

_HEAL_PARTIAL_NOTES_BY_AUDIT_TYPE = {
    "launch": "Partial — requires pageload metric, Send Beacon chain, and post-heal verify",
    "gtm": "Partial — scoped GA4/GTM tag deploy; site embed is out of scope",
}


def normalize_capabilities_audit_type(audit_type: str) -> str:
    # Wrap: single source of truth is normalize_platform_id; empty stays empty for validation.
    if audit_type is None or str(audit_type).strip() == "":
        return ""
    return normalize_platform_id(audit_type, default="")


def normalize_audit_types(values: List[str]) -> List[str]:
    """Normalize, dedupe (order preserved), and validate audit platform identifiers."""
    if not values:
        raise ValueError("audit_types must include at least one platform")
    seen: Set[str] = set()
    result: List[str] = []
    for raw in values:
        normalized = normalize_capabilities_audit_type(raw)
        if normalized not in VALID_AUDIT_TYPES:
            raise ValueError(
                f"Unsupported audit_type '{raw}'. Expected one of: {', '.join(sorted(VALID_AUDIT_TYPES))}"
            )
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def is_diagnosis_supported_filter_key(
    *,
    engine_gate: Optional[str],
    execution_profile: Optional[str],
    is_active: bool,
) -> bool:
    if not is_active:
        return False
    gate = str(engine_gate or "").strip().lower()
    profile = str(execution_profile or "").strip().lower()
    if gate in _PLANNED_ENGINE_GATES or profile in _PLANNED_EXECUTION_PROFILES:
        return False
    return True


def _capability_flags(
    audit_type: str,
    key: str,
    *,
    engine_gate: Optional[str],
    execution_profile: Optional[str],
    is_active: bool,
    heal_issue_types: List[str],
) -> Tuple[bool, bool, Optional[str]]:
    normalized = normalize_capabilities_audit_type(audit_type)
    diagnosis_supported = is_diagnosis_supported_filter_key(
        engine_gate=engine_gate,
        execution_profile=execution_profile,
        is_active=is_active,
    )
    if not diagnosis_supported:
        return False, False, None

    if normalized == "aep_websdk":
        return True, False, "AEP heal not implemented"

    gate = str(engine_gate or "").strip().lower()
    if gate == INFRASTRUCTURE_ENGINE_GATE:
        return True, True, _HEAL_PARTIAL_NOTES_BY_AUDIT_TYPE.get(normalized)

    heal_supported = bool(heal_issue_types)
    return diagnosis_supported, heal_supported, None


def get_diagnosis_capabilities(
    audit_type: str,
    session=None,
) -> Dict[str, Any]:
    """Return per-subtype support flags for a platform audit type."""
    normalized = normalize_capabilities_audit_type(audit_type)
    if normalized not in VALID_AUDIT_TYPES:
        raise ValueError(
            f"Unsupported audit_type '{audit_type}'. Expected one of: {', '.join(sorted(VALID_AUDIT_TYPES))}"
        )

    filters = get_audit_interaction_filters(session)
    filter_keys: List[Dict[str, Any]] = []

    for item in sorted(filters.filter_keys, key=lambda row: (row.sort_order, row.key)):
        if not item.is_active:
            continue
        diagnosis_supported, heal_supported, notes = _capability_flags(
            normalized,
            item.key,
            engine_gate=item.engine_gate,
            execution_profile=item.execution_profile,
            is_active=item.is_active,
            heal_issue_types=list(item.heal_issue_types or []),
        )
        row: Dict[str, Any] = {
            "key": item.key,
            "label": item.label,
            "engine_gate": item.engine_gate,
            "execution_profile": item.execution_profile,
            "taxonomy_category_key": item.taxonomy_category_key,
            "taxonomy_category_label": item.taxonomy_category_label,
            "taxonomy_category_sort_order": item.taxonomy_category_sort_order,
            "supported": diagnosis_supported,
            "diagnosis_supported": diagnosis_supported,
            "heal_supported": heal_supported,
        }
        if notes:
            row["notes"] = notes
        filter_keys.append(row)

    return {
        "audit_type": normalized,
        "filter_keys": filter_keys,
        "supported_interaction_keys": [row["key"] for row in filter_keys if row["supported"]],
        "heal_supported_interaction_keys": [
            row["key"] for row in filter_keys if row.get("heal_supported")
        ],
        "discovery_modes": [
            {
                "id": "off",
                "label": "Legacy",
                "description": "Standard audit checks; no contract comparison.",
            },
            {
                "id": "inventory_only",
                "label": "Discovery inventory",
                "description": "Discover interactions and attach expected contracts.",
            },
            {
                "id": "prescriptive",
                "label": "Prescriptive audit",
                "description": (
                    "Compare observed tracking to blueprint contracts "
                    "(phone/WhatsApp MVP on Launch)."
                ),
                "supported": normalized == "launch",
            },
        ],
        "taxonomy": _taxonomy_with_support(filters, normalized),
    }


def _taxonomy_with_support(filters, audit_type: str) -> List[Dict[str, Any]]:
    groups = filters.to_taxonomy_groups()
    issue_types_by_key = filters.filter_key_to_issue_types
    for group in groups:
        for interaction in group.get("interactions") or []:
            key = str(interaction.get("key") or "")
            heal_issue_types = list(issue_types_by_key.get(key) or [])
            diagnosis_supported, heal_supported, notes = _capability_flags(
                audit_type,
                key,
                engine_gate=interaction.get("engine_gate"),
                execution_profile=interaction.get("execution_profile"),
                is_active=bool(interaction.get("is_active", True)),
                heal_issue_types=heal_issue_types,
            )
            interaction["supported"] = diagnosis_supported
            interaction["diagnosis_supported"] = diagnosis_supported
            interaction["heal_supported"] = heal_supported
            if notes:
                interaction["notes"] = notes
    return groups

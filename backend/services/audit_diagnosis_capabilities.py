"""Platform capability matrix for interaction subtypes per audit type."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from services.audit_interaction_filter_service import get_audit_interaction_filters

VALID_AUDIT_TYPES = frozenset({"launch", "gtm", "aep_websdk"})

# Subtype keys supported per platform shell (post Phase 8 parity).
SUPPORTED_KEYS_BY_AUDIT_TYPE: Dict[str, Set[str]] = {
    "launch": {
        "page_load",
        "form",
        "scroll",
        "cta",
        "text_link",
        "hero_banner",
        "popup",
        "logo_home",
        "hover",
        "click_phone",
        "click_whatsapp",
        "dropdown",
        "location",
        "click_to_top",
        "search",
    },
    "gtm": {
        "page_load",
        "form",
        "scroll",
        "cta",
        "text_link",
        "hero_banner",
        "popup",
        "logo_home",
        "hover",
        "click_phone",
        "click_whatsapp",
        "dropdown",
        "location",
        "click_to_top",
        "search",
    },
    "aep_websdk": {
        "page_load",
        "form",
        "scroll",
        "cta",
        "text_link",
        "hero_banner",
        "popup",
        "logo_home",
        "hover",
        "click_phone",
        "click_whatsapp",
        "dropdown",
        "location",
        "click_to_top",
        "search",
    },
}


def get_diagnosis_capabilities(
    audit_type: str,
    session=None,
) -> Dict[str, Any]:
    """Return per-subtype support flags for a platform audit type."""
    normalized = str(audit_type or "").strip().lower()
    if normalized not in VALID_AUDIT_TYPES:
        raise ValueError(
            f"Unsupported audit_type '{audit_type}'. Expected one of: {', '.join(sorted(VALID_AUDIT_TYPES))}"
        )

    supported_keys = SUPPORTED_KEYS_BY_AUDIT_TYPE.get(normalized, set())
    filters = get_audit_interaction_filters(session)
    filter_keys: List[Dict[str, Any]] = []

    for item in sorted(filters.filter_keys, key=lambda row: (row.sort_order, row.key)):
        if not item.is_active:
            continue
        is_supported = item.key in supported_keys
        filter_keys.append(
            {
                "key": item.key,
                "label": item.label,
                "engine_gate": item.engine_gate,
                "execution_profile": item.execution_profile,
                "taxonomy_category_key": item.taxonomy_category_key,
                "taxonomy_category_label": item.taxonomy_category_label,
                "taxonomy_category_sort_order": item.taxonomy_category_sort_order,
                "supported": is_supported,
            }
        )

    return {
        "audit_type": normalized,
        "filter_keys": filter_keys,
        "supported_interaction_keys": [row["key"] for row in filter_keys if row["supported"]],
        "taxonomy": _taxonomy_with_support(filters, supported_keys),
    }


def _taxonomy_with_support(filters, supported_keys: Set[str]) -> List[Dict[str, Any]]:
    groups = filters.to_taxonomy_groups()
    for group in groups:
        for interaction in group.get("interactions") or []:
            key = str(interaction.get("key") or "")
            interaction["supported"] = key in supported_keys
    return groups

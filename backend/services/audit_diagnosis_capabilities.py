"""Platform capability matrix for interaction subtypes per audit type."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from services.audit_interaction_filter_service import get_audit_interaction_filters

VALID_AUDIT_TYPES = frozenset({"launch", "gtm", "aep_websdk"})

# UI / project metadata often uses adobe_launch; audit engines use launch.
_AUDIT_TYPE_ALIASES = {
    "adobe_launch": "launch",
    "adobe": "launch",
    "aep": "aep_websdk",
}


def normalize_capabilities_audit_type(audit_type: str) -> str:
    normalized = str(audit_type or "").strip().lower()
    return _AUDIT_TYPE_ALIASES.get(normalized, normalized)

_ALL_INTERACTION_KEYS = frozenset(
    {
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
    }
)

# Subtype keys supported per platform shell (post Phase 8 parity).
SUPPORTED_KEYS_BY_AUDIT_TYPE: Dict[str, Set[str]] = {
    "launch": set(_ALL_INTERACTION_KEYS),
    "gtm": set(_ALL_INTERACTION_KEYS),
    "aep_websdk": set(_ALL_INTERACTION_KEYS),
}

# Auto-heal support: AEP has no scoped heal yet; page_load heal is partial on Launch/GTM.
HEAL_SUPPORTED_KEYS_BY_AUDIT_TYPE: Dict[str, Set[str]] = {
    "launch": set(_ALL_INTERACTION_KEYS) - {"page_load"},
    "gtm": set(_ALL_INTERACTION_KEYS) - {"page_load"},
    "aep_websdk": set(),
}

HEAL_PARTIAL_KEYS_BY_AUDIT_TYPE: Dict[str, Set[str]] = {
    "launch": {"page_load"},
    "gtm": {"page_load"},
    "aep_websdk": set(),
}

HEAL_NOTES_BY_AUDIT_TYPE_AND_KEY: Dict[str, Dict[str, str]] = {
    "aep_websdk": {
        key: "AEP heal not implemented"
        for key in _ALL_INTERACTION_KEYS
    },
    "launch": {
        "page_load": "Partial — requires pageload metric, Send Beacon chain, and post-heal verify",
    },
    "gtm": {
        "page_load": "Partial — scoped GA4/GTM tag deploy; site embed is out of scope",
    },
}


def _capability_flags(audit_type: str, key: str) -> Tuple[bool, bool, Optional[str]]:
    normalized = normalize_capabilities_audit_type(audit_type)
    diagnosis_supported = key in SUPPORTED_KEYS_BY_AUDIT_TYPE.get(normalized, set())
    heal_supported = key in HEAL_SUPPORTED_KEYS_BY_AUDIT_TYPE.get(normalized, set())
    notes = (HEAL_NOTES_BY_AUDIT_TYPE_AND_KEY.get(normalized) or {}).get(key)
    if key in HEAL_PARTIAL_KEYS_BY_AUDIT_TYPE.get(normalized, set()):
        heal_supported = True
    if not heal_supported and not notes and normalized != "aep_websdk":
        notes = None
    return diagnosis_supported, heal_supported, notes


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

    supported_keys = SUPPORTED_KEYS_BY_AUDIT_TYPE.get(normalized, set())
    filters = get_audit_interaction_filters(session)
    filter_keys: List[Dict[str, Any]] = []

    for item in sorted(filters.filter_keys, key=lambda row: (row.sort_order, row.key)):
        if not item.is_active:
            continue
        diagnosis_supported, heal_supported, notes = _capability_flags(normalized, item.key)
        is_supported = diagnosis_supported
        row: Dict[str, Any] = {
            "key": item.key,
            "label": item.label,
            "engine_gate": item.engine_gate,
            "execution_profile": item.execution_profile,
            "taxonomy_category_key": item.taxonomy_category_key,
            "taxonomy_category_label": item.taxonomy_category_label,
            "taxonomy_category_sort_order": item.taxonomy_category_sort_order,
            "supported": is_supported,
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
        "taxonomy": _taxonomy_with_support(filters, supported_keys, normalized),
    }


def _taxonomy_with_support(filters, supported_keys: Set[str], audit_type: str) -> List[Dict[str, Any]]:
    groups = filters.to_taxonomy_groups()
    for group in groups:
        for interaction in group.get("interactions") or []:
            key = str(interaction.get("key") or "")
            diagnosis_supported, heal_supported, notes = _capability_flags(audit_type, key)
            interaction["supported"] = diagnosis_supported
            interaction["diagnosis_supported"] = diagnosis_supported
            interaction["heal_supported"] = heal_supported
            if notes:
                interaction["notes"] = notes
    return groups

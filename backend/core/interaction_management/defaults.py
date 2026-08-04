"""Default domains, tiers, and seed helpers for Interaction Management."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from models.interaction_management import (
    DEFAULT_PLATFORMS,
    PROFILE_TYPE_DEFAULT,
    PROFILE_TYPE_DOMAIN,
    make_domain_tier_key,
    parse_domain_tier_key,
)

# Real domains (customer/site), not industry types.
# industry is optional metadata (e.g. xerabank → banking).
SEED_DOMAINS: List[Dict[str, Any]] = [
    {
        "key": "xerabank",
        "name": "XeraBank",
        "industry": "banking",
        "description": "Banking domain example — Tier 1/2/3 hold categorized interactions.",
        "sort_order": 0,
    },
]

TIER_PROFILES: List[Dict[str, str]] = [
    {"key": "tier_1", "name": "Tier 1"},
    {"key": "tier_2", "name": "Tier 2"},
    {"key": "tier_3", "name": "Tier 3"},
]

INDUSTRY_OPTIONS: List[Dict[str, str]] = [
    {"key": "banking", "name": "Banking"},
    {"key": "ecommerce", "name": "E-commerce"},
    {"key": "healthcare", "name": "Healthcare"},
    {"key": "insurance", "name": "Insurance"},
    {"key": "travel", "name": "Travel"},
    {"key": "education", "name": "Education"},
]


def resolve_profile_label(
    profile_type: str,
    profile_key: str,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
    domain_name: Optional[str] = None,
) -> str:
    if profile_type == PROFILE_TYPE_DEFAULT:
        return "Default"

    resolved_domain, resolved_tier = parse_domain_tier_key(profile_key)
    domain = domain_key or resolved_domain or ""
    tier = tier_key or resolved_tier or "tier_1"

    label_domain = domain_name or (domain.replace("_", " ").title() if domain else "Domain")
    tier_name = next(
        (item["name"] for item in TIER_PROFILES if item["key"] == tier),
        tier.replace("_", " ").title() or "Tier",
    )
    return f"{label_domain} · {tier_name}"


def profile_catalog(domains: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {
        "profile_types": [
            {
                "key": PROFILE_TYPE_DEFAULT,
                "name": "Default",
                "description": "Standard interactions shared across every website and project.",
                "available": True,
            },
            {
                "key": PROFILE_TYPE_DOMAIN,
                "name": "Domain + Tier",
                "description": "Real domains (e.g. XeraBank) with Tier 1/2/3 classification and categories.",
                "available": True,
            },
        ],
        "domains": domains or [],
        "tiers": TIER_PROFILES,
        "industries": INDUSTRY_OPTIONS,
        "hierarchy": {
            "description": "Default → Domain (e.g. XeraBank) → Tier → Category → Interaction",
            "levels": [
                {"key": "default", "name": "Default"},
                {"key": "domain", "name": "Domain (customer/site)"},
                {"key": "tier", "name": "Tier (within domain)"},
                {"key": "category", "name": "Category (within tier)"},
                {"key": "interaction", "name": "Interaction"},
            ],
        },
    }


def normalize_selected_profile(
    profile_type: Optional[str],
    profile_key: Optional[str] = None,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
    domain_name: Optional[str] = None,
    default_domain_key: str = "xerabank",
) -> Dict[str, str]:
    cleaned_type = (profile_type or PROFILE_TYPE_DEFAULT).strip().lower()
    if cleaned_type not in {PROFILE_TYPE_DEFAULT, PROFILE_TYPE_DOMAIN}:
        if cleaned_type == "tier":
            cleaned_type = PROFILE_TYPE_DOMAIN
        else:
            cleaned_type = PROFILE_TYPE_DEFAULT

    if cleaned_type == PROFILE_TYPE_DEFAULT:
        return {
            "profile_type": PROFILE_TYPE_DEFAULT,
            "profile_key": "default",
            "domain_key": "",
            "tier_key": "",
            "profile_label": "Default",
        }

    parsed_domain, parsed_tier = parse_domain_tier_key(profile_key or "")
    resolved_domain = (domain_key or parsed_domain or default_domain_key).strip().lower()
    resolved_tier = (tier_key or parsed_tier or "tier_1").strip().lower()
    composed_key = make_domain_tier_key(resolved_domain, resolved_tier)
    return {
        "profile_type": PROFILE_TYPE_DOMAIN,
        "profile_key": composed_key,
        "domain_key": resolved_domain,
        "tier_key": resolved_tier,
        "profile_label": resolve_profile_label(
            PROFILE_TYPE_DOMAIN,
            composed_key,
            domain_key=resolved_domain,
            tier_key=resolved_tier,
            domain_name=domain_name,
        ),
    }


def seed_rows_from_filter_keys(filter_keys: List[Any]) -> List[Dict[str, Any]]:
    """Build Default-profile seed rows from audit interaction filter keys."""
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(filter_keys):
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
            if not key:
                continue
            name = str(item.get("label") or key)
            category = item.get("taxonomy_category_label")
            category_key = item.get("taxonomy_category_key")
            is_active = bool(item.get("is_active", True))
            sort_order = int(item.get("sort_order") or index)
            description = item.get("description")
        else:
            key = str(getattr(item, "key", None) or "").strip()
            if not key:
                continue
            name = str(getattr(item, "label", None) or key)
            category = getattr(item, "taxonomy_category_label", None)
            category_key = getattr(item, "taxonomy_category_key", None)
            is_active = bool(getattr(item, "is_active", True))
            sort_order = int(getattr(item, "sort_order", 0) or index)
            description = getattr(item, "description", None)

        rows.append(
            {
                "profile_type": PROFILE_TYPE_DEFAULT,
                "profile_key": "default",
                "domain_key": None,
                "tier_key": None,
                "interaction_key": key,
                "name": name,
                "category": category,
                "category_key": category_key,
                "scan_page": True,
                "scan_deep": True,
                "scan_tag": True,
                "platforms": list(DEFAULT_PLATFORMS),
                "is_active": is_active,
                "sort_order": sort_order,
                "description": description,
            }
        )
    return rows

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

DOMAIN_PROFILES: List[Dict[str, str]] = [
    {"key": "banking", "name": "Banking"},
    {"key": "ecommerce", "name": "E-commerce"},
    {"key": "healthcare", "name": "Healthcare"},
    {"key": "insurance", "name": "Insurance"},
    {"key": "travel", "name": "Travel"},
    {"key": "education", "name": "Education"},
]

TIER_PROFILES: List[Dict[str, str]] = [
    {"key": "tier_1", "name": "Tier 1"},
    {"key": "tier_2", "name": "Tier 2"},
    {"key": "tier_3", "name": "Tier 3"},
]


def resolve_profile_label(
    profile_type: str,
    profile_key: str,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
) -> str:
    if profile_type == PROFILE_TYPE_DEFAULT:
        return "Default"

    resolved_domain, resolved_tier = parse_domain_tier_key(profile_key)
    domain = domain_key or resolved_domain or ""
    tier = tier_key or resolved_tier or "tier_1"

    domain_name = next(
        (item["name"] for item in DOMAIN_PROFILES if item["key"] == domain),
        domain.replace("_", " ").title() or "Domain",
    )
    tier_name = next(
        (item["name"] for item in TIER_PROFILES if item["key"] == tier),
        tier.replace("_", " ").title() or "Tier",
    )
    return f"{domain_name} · {tier_name}"


def profile_catalog() -> Dict[str, Any]:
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
                "name": "Domain",
                "description": "Domain profiles with tier classification (e.g. Banking · Tier 1).",
                "available": True,
            },
        ],
        "domains": DOMAIN_PROFILES,
        "tiers": TIER_PROFILES,
        "hierarchy": {
            "description": "Default → Domain → Tier classification within that domain",
            "levels": [
                {"key": "default", "name": "Default"},
                {"key": "domain", "name": "Domain"},
                {"key": "tier", "name": "Tier (within domain)"},
            ],
        },
    }


def normalize_selected_profile(
    profile_type: Optional[str],
    profile_key: Optional[str] = None,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
) -> Dict[str, str]:
    cleaned_type = (profile_type or PROFILE_TYPE_DEFAULT).strip().lower()
    if cleaned_type not in {PROFILE_TYPE_DEFAULT, PROFILE_TYPE_DOMAIN}:
        # Legacy standalone "tier" requests map into domain+tier.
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
    resolved_domain = (domain_key or parsed_domain or "banking").strip().lower()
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

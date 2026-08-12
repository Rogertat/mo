"""Default tiers and seed helpers for Interaction Management."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from core.interaction_management.hierarchy import HIERARCHY_DESCRIPTION, HIERARCHY_LEVELS
from models.interaction_management import (
    PROFILE_TYPE_DEFAULT,
    PROFILE_TYPE_DOMAIN,
    make_tier_profile_key,
    parse_tier_profile_key,
)

# Kept for legacy DB rows / optional metadata; UI no longer manages domains.
SEED_DOMAINS: List[Dict[str, Any]] = [
    {
        "key": "xerabank",
        "name": "XeraBank",
        "industry": "banking",
        "description": "Legacy domain seed (tier profiles are domain-independent).",
        "sort_order": 0,
    },
]

TIER_PROFILES: List[Dict[str, str]] = [
    {"key": "tier_1", "name": "Tier 1"},
    {"key": "tier_2", "name": "Tier 2"},
    {"key": "tier_3", "name": "Tier 3"},
    {"key": "not_applicable", "name": "Not Applicable"},
]

VALID_TIER_KEYS = frozenset(item["key"] for item in TIER_PROFILES)

# Retired audit filter keys that must never appear in Interaction Management catalogs.
RETIRED_INTERACTION_KEYS: frozenset[str] = frozenset({"cta"})

INDUSTRY_OPTIONS: List[Dict[str, str]] = [
    {"key": "banking", "name": "Banking"},
    {"key": "ecommerce", "name": "E-commerce"},
    {"key": "healthcare", "name": "Healthcare"},
    {"key": "insurance", "name": "Insurance"},
    {"key": "travel", "name": "Travel"},
    {"key": "education", "name": "Education"},
]

# Each registry interaction is assigned to exactly one tier for the initial seed.
TIER_1_INTERACTION_KEYS: Set[str] = {
    "page_load",
    "button_click",
    "text_link",
    "logo_home",
    "click_phone",
    "click_whatsapp",
    "click_to_top",
    "card_click",
    "image_click",
    "menu_navigation",
    "hamburger_menu",
    "breadcrumb_navigation",
    "pagination",
    "sidebar_navigation",
    "anchor_link_navigation",
    "form",
    "search",
    "text_input",
    "scroll",
    "login",
}

TIER_2_INTERACTION_KEYS: Set[str] = {
    "hover",
    "hover_animation",
    "hover_tooltip",
    "hover_dropdown",
    "hover_zoom",
    "dropdown",
    "multi_select_dropdown",
    "tabs",
    "filters",
    "sort_selection",
    "category_selection",
    "location",
    "checkbox_selection",
    "radio_button_selection",
    "date_picker",
    "file_upload",
    "otp_input",
    "signup",
    "password_toggle",
    "otp_verification",
    "forgot_password",
    "social_login",
    "hero_banner",
    "carousel_slider",
    "video_play_pause",
    "popup",
    "modal_interaction",
}

TIER_3_INTERACTION_KEYS: Set[str] = {
    "horizontal_scroll",
    "infinite_scroll",
    "sticky_scroll",
    "scroll_reveal_animation",
    "parallax_scroll",
    "image_zoom",
    "lightbox_interaction",
    "gallery_interaction",
    "alert_popup",
    "tooltip",
    "side_drawer",
    "fullscreen_overlay",
    "swipe",
    "drag_and_drop",
    "pinch_zoom",
    "pull_to_refresh",
    "long_press",
    "loading_indicators",
    "progress_bars",
}

NOT_APPLICABLE_INTERACTION_KEYS: Set[str] = {
    "success_messages",
    "error_messages",
    "toast_notifications",
    "confirmation_dialogs",
}

TIER_INTERACTION_KEYS: Dict[str, Set[str]] = {
    "tier_1": TIER_1_INTERACTION_KEYS,
    "tier_2": TIER_2_INTERACTION_KEYS,
    "tier_3": TIER_3_INTERACTION_KEYS,
    "not_applicable": NOT_APPLICABLE_INTERACTION_KEYS,
}

CANONICAL_INTERACTION_KEYS: frozenset[str] = frozenset(
    key for keys in TIER_INTERACTION_KEYS.values() for key in keys
)


def is_retired_interaction_key(interaction_key: str) -> bool:
    return str(interaction_key or "").strip().lower() in RETIRED_INTERACTION_KEYS


def default_tier_for_interaction_key(interaction_key: str) -> str:
    """Return the seeded tier bucket for a filter key (fallback: not_applicable)."""
    key = str(interaction_key or "").strip().lower()
    if key in RETIRED_INTERACTION_KEYS:
        return ""
    for tier_key, keys in TIER_INTERACTION_KEYS.items():
        if key in keys:
            return tier_key
    return "not_applicable"


def resolve_profile_label(
    profile_type: str,
    profile_key: str,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
    domain_name: Optional[str] = None,
) -> str:
    _ = domain_key, domain_name
    if profile_type == PROFILE_TYPE_DEFAULT:
        return "Default"

    resolved_tier = (
        tier_key
        or parse_tier_profile_key(profile_key)
        or "tier_1"
    )
    return next(
        (item["name"] for item in TIER_PROFILES if item["key"] == resolved_tier),
        resolved_tier.replace("_", " ").title() or "Tier",
    )


def profile_catalog(domains: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    return {
        "profile_types": [
            {
                "key": PROFILE_TYPE_DEFAULT,
                "name": "Default",
                "description": "All baseline interactions shared across every website and project.",
                "available": True,
            },
            {
                "key": PROFILE_TYPE_DOMAIN,
                "name": "Tier",
                "description": "Split interactions into Tier 1 / 2 / 3 / Not Applicable for tier-based audits.",
                "available": True,
            },
        ],
        "domains": domains or [],
        "tiers": TIER_PROFILES,
        "industries": INDUSTRY_OPTIONS,
        "hierarchy": {
            "description": HIERARCHY_DESCRIPTION,
            "levels": list(HIERARCHY_LEVELS),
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
    _ = domain_name, default_domain_key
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

    # Prefer explicit tier_key; else parse legacy domain__tier or tier-only keys.
    legacy_domain = ""
    resolved_tier = (tier_key or "").strip().lower()
    if not resolved_tier:
        parsed_domain, parsed_tier = None, None
        raw_key = (profile_key or "").strip().lower()
        if raw_key and "__" in raw_key:
            from models.interaction_management import parse_domain_tier_key

            parsed_domain, parsed_tier = parse_domain_tier_key(raw_key)
            legacy_domain = (domain_key or parsed_domain or "").strip().lower()
            resolved_tier = (parsed_tier or "tier_1").strip().lower()
        else:
            resolved_tier = parse_tier_profile_key(raw_key) or "tier_1"
    else:
        legacy_domain = (domain_key or "").strip().lower()

    if resolved_tier not in VALID_TIER_KEYS:
        resolved_tier = "tier_1"

    composed_key = make_tier_profile_key(resolved_tier)
    return {
        "profile_type": PROFILE_TYPE_DOMAIN,
        "profile_key": composed_key,
        "domain_key": legacy_domain,
        "tier_key": resolved_tier,
        "profile_label": resolve_profile_label(
            PROFILE_TYPE_DOMAIN,
            composed_key,
            tier_key=resolved_tier,
        ),
    }


def _row_from_filter_item(
    item: Any,
    *,
    index: int,
    profile_type: str,
    profile_key: str,
    domain_key: Optional[str],
    tier_key: Optional[str],
) -> Optional[Dict[str, Any]]:
    if isinstance(item, dict):
        key = str(item.get("key") or "").strip()
        if not key:
            return None
        name = str(item.get("label") or key)
        category = item.get("taxonomy_category_label")
        category_key = item.get("taxonomy_category_key")
        is_active = bool(item.get("is_active", True))
        sort_order = int(item.get("sort_order") or index)
        description = item.get("description")
    else:
        key = str(getattr(item, "key", None) or "").strip()
        if not key:
            return None
        name = str(getattr(item, "label", None) or key)
        category = getattr(item, "taxonomy_category_label", None)
        category_key = getattr(item, "taxonomy_category_key", None)
        is_active = bool(getattr(item, "is_active", True))
        sort_order = int(getattr(item, "sort_order", 0) or index)
        description = getattr(item, "description", None)

    return {
        "profile_type": profile_type,
        "profile_key": profile_key,
        "domain_key": domain_key,
        "tier_key": tier_key,
        "interaction_key": key,
        "name": name,
        "category": category,
        "category_key": category_key,
        "is_active": is_active,
        "sort_order": sort_order,
        "description": description,
    }


def seed_rows_from_filter_keys(filter_keys: List[Any]) -> List[Dict[str, Any]]:
    """Build Default-profile seed rows from audit interaction filter keys."""
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(filter_keys):
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip().lower()
        else:
            key = str(getattr(item, "key", None) or "").strip().lower()
        if not key or is_retired_interaction_key(key):
            continue
        row = _row_from_filter_item(
            item,
            index=index,
            profile_type=PROFILE_TYPE_DEFAULT,
            profile_key="default",
            domain_key=None,
            tier_key=None,
        )
        if row:
            rows.append(row)
    return rows


def seed_rows_for_tier_profiles(filter_keys: List[Any]) -> List[Dict[str, Any]]:
    """Split registry interactions across Tier 1/2/3/Not Applicable profiles."""
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(filter_keys):
        key = ""
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip().lower()
        else:
            key = str(getattr(item, "key", None) or "").strip().lower()
        if not key or is_retired_interaction_key(key):
            continue
        # Only the curated catalog (~70 keys) is managed in tiers — skip legacy extras.
        if key not in CANONICAL_INTERACTION_KEYS:
            continue
        tier_key = default_tier_for_interaction_key(key)
        if not tier_key:
            continue
        profile_key = make_tier_profile_key(tier_key)
        row = _row_from_filter_item(
            item,
            index=index,
            profile_type=PROFILE_TYPE_DOMAIN,
            profile_key=profile_key,
            domain_key=None,
            tier_key=tier_key,
        )
        if row:
            rows.append(row)
    return rows

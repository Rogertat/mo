"""Interaction Management profile entries (Default + Domain/Tier hierarchy)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import Column, JSON, UniqueConstraint
from sqlmodel import Field, SQLModel

from models.base import utc_now

PROFILE_TYPE_DEFAULT = "default"
# Stored value remains "domain" for DB compatibility; UI/API label is "Tier".
PROFILE_TYPE_DOMAIN = "domain"

VALID_PROFILE_TYPES = frozenset({PROFILE_TYPE_DEFAULT, PROFILE_TYPE_DOMAIN})

# Legacy DB column defaults (not exposed via Interaction Management API).
DEFAULT_PLATFORMS = ["adobe_launch", "gtm", "aep"]

DOMAIN_TIER_SEPARATOR = "__"
TIER_ONLY_KEYS = frozenset({"tier_1", "tier_2", "tier_3", "not_applicable"})


def make_tier_profile_key(tier_key: str) -> str:
    """Compose storage key for a tier-only profile (no domain)."""
    tier = (tier_key or "").strip().lower() or "tier_1"
    if tier not in TIER_ONLY_KEYS and not tier.startswith("tier_"):
        tier = "tier_1"
    return tier


def parse_tier_profile_key(profile_key: str) -> Optional[str]:
    """Return tier key from a tier-only or legacy ``domain__tier`` profile key."""
    key = (profile_key or "").strip().lower()
    if not key or key == "default":
        return None
    if DOMAIN_TIER_SEPARATOR in key:
        _domain, tier = key.split(DOMAIN_TIER_SEPARATOR, 1)
        return tier or "tier_1"
    if key in TIER_ONLY_KEYS or key.startswith("tier_"):
        return key
    return None


def make_domain_tier_key(domain_key: str, tier_key: str) -> str:
    """Compose storage key. Empty domain → tier-only key."""
    domain = (domain_key or "").strip().lower()
    tier = (tier_key or "").strip().lower() or "tier_1"
    if not domain:
        return make_tier_profile_key(tier)
    return f"{domain}{DOMAIN_TIER_SEPARATOR}{tier}"


def parse_domain_tier_key(profile_key: str) -> Tuple[Optional[str], Optional[str]]:
    """Split ``xerabank__tier_1`` or return ``(None, tier_1)`` for tier-only keys."""
    key = (profile_key or "").strip().lower()
    if not key or key == "default":
        return None, None
    if DOMAIN_TIER_SEPARATOR not in key:
        if key in TIER_ONLY_KEYS or key.startswith("tier_"):
            return None, key
        return key, "tier_1"
    domain, tier = key.split(DOMAIN_TIER_SEPARATOR, 1)
    return domain or None, tier or "tier_1"


class InteractionManagementDomainDB(SQLModel, table=True):
    """Real customer/site domains that own Tier 1/2/3 interaction sets.

    Example:
      key=xerabank, name=XeraBank, industry=banking
    """

    __tablename__ = "interaction_management_domains"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=64, unique=True, index=True)
    name: str = Field(max_length=128)
    industry: Optional[str] = Field(default=None, max_length=64, index=True)
    description: Optional[str] = Field(default=None, max_length=512)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Config:
        from_attributes = True


class InteractionManagementEntryDB(SQLModel, table=True):
    """Per-profile interaction configuration used by Interaction Management UI.

    Taxonomy hierarchy:
      Category (Click Interactions, Form, …)
        ↓
      Interaction (button_click, click_phone, …)

    Profile overlay (optional):
      Default
        or
      Tier (1 / 2 / 3 / Not Applicable)

    Tier rows use:
      profile_type=domain  (legacy storage name; UI label is Tier)
      profile_key=``tier_1`` | ``tier_2`` | ``tier_3`` | ``not_applicable``
      tier_key stored explicitly; domain_key is optional/legacy.
    """

    __tablename__ = "interaction_management_entries"
    __table_args__ = (
        UniqueConstraint(
            "profile_type",
            "profile_key",
            "interaction_key",
            name="uq_interaction_mgmt_profile_key",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    profile_type: str = Field(max_length=16, index=True, default=PROFILE_TYPE_DEFAULT)
    profile_key: str = Field(max_length=64, index=True, default="default")
    domain_key: Optional[str] = Field(default=None, max_length=64, index=True)
    tier_key: Optional[str] = Field(default=None, max_length=32, index=True)
    interaction_key: str = Field(max_length=64, index=True)
    name: str = Field(max_length=128)
    category: Optional[str] = Field(default=None, max_length=128)
    category_key: Optional[str] = Field(default=None, max_length=64)
    scan_page: bool = Field(default=True)
    scan_deep: bool = Field(default=True)
    scan_tag: bool = Field(default=True)
    platforms: List[str] = Field(
        default_factory=lambda: list(DEFAULT_PLATFORMS),
        sa_column=Column(JSON),
    )
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    description: Optional[str] = Field(default=None, max_length=512)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Config:
        from_attributes = True


def domain_to_dict(row: InteractionManagementDomainDB) -> Dict[str, Any]:
    return {
        "id": row.id,
        "key": row.key,
        "name": row.name,
        "industry": row.industry,
        "description": row.description,
        "is_active": bool(row.is_active),
        "sort_order": int(row.sort_order or 0),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def entry_to_dict(row: InteractionManagementEntryDB) -> Dict[str, Any]:
    domain_key = row.domain_key
    tier_key = row.tier_key
    if row.profile_type == PROFILE_TYPE_DOMAIN:
        # profile_key is the source of truth for which tier owns this row.
        parsed_domain, parsed_tier = parse_domain_tier_key(row.profile_key)
        domain_key = domain_key or parsed_domain
        tier_key = parsed_tier or tier_key
    return {
        "id": row.id,
        "profile_type": row.profile_type,
        "profile_key": row.profile_key,
        "domain_key": domain_key,
        "tier_key": tier_key,
        "interaction_key": row.interaction_key,
        "name": row.name,
        "category": row.category,
        "category_key": row.category_key,
        "is_active": bool(row.is_active),
        "sort_order": int(row.sort_order or 0),
        "description": row.description,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }

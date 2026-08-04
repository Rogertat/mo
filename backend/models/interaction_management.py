"""Interaction Management profile entries (Default + Domain/Tier hierarchy)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import Column, JSON, UniqueConstraint
from sqlmodel import Field, SQLModel

from models.base import utc_now

PROFILE_TYPE_DEFAULT = "default"
PROFILE_TYPE_DOMAIN = "domain"

VALID_PROFILE_TYPES = frozenset({PROFILE_TYPE_DEFAULT, PROFILE_TYPE_DOMAIN})

PLATFORM_ADOBE_LAUNCH = "adobe_launch"
PLATFORM_GTM = "gtm"
PLATFORM_AEP = "aep"

VALID_PLATFORMS = frozenset({PLATFORM_ADOBE_LAUNCH, PLATFORM_GTM, PLATFORM_AEP})

DEFAULT_PLATFORMS = [PLATFORM_ADOBE_LAUNCH, PLATFORM_GTM, PLATFORM_AEP]

DOMAIN_TIER_SEPARATOR = "__"


def make_domain_tier_key(domain_key: str, tier_key: str) -> str:
    """Compose storage key for a real domain + tier classification."""
    domain = (domain_key or "").strip().lower()
    tier = (tier_key or "").strip().lower() or "tier_1"
    if not domain:
        raise ValueError("domain_key is required for domain profiles")
    return f"{domain}{DOMAIN_TIER_SEPARATOR}{tier}"


def parse_domain_tier_key(profile_key: str) -> Tuple[Optional[str], Optional[str]]:
    """Split ``xerabank__tier_1`` into (``xerabank``, ``tier_1``)."""
    key = (profile_key or "").strip().lower()
    if not key or key == "default":
        return None, None
    if DOMAIN_TIER_SEPARATOR not in key:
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

    Hierarchy:
      Default
        ↓
      Domain (e.g. XeraBank)
        ↓
      Tier classification within that domain (Tier 1 / Tier 2 / Tier 3)
        ↓
      Category (Click Interactions, Form, …)
        ↓
      Interaction

    Domain rows use:
      profile_type=domain
      profile_key=``{domain_key}__{tier_key}``  (e.g. xerabank__tier_1)
      domain_key / tier_key stored explicitly for queries and UI.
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


def normalize_platforms(value: Any) -> List[str]:
    if not isinstance(value, list):
        return list(DEFAULT_PLATFORMS)
    cleaned = [str(item).strip() for item in value if str(item).strip() in VALID_PLATFORMS]
    return cleaned or list(DEFAULT_PLATFORMS)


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
    if row.profile_type == PROFILE_TYPE_DOMAIN and (not domain_key or not tier_key):
        parsed_domain, parsed_tier = parse_domain_tier_key(row.profile_key)
        domain_key = domain_key or parsed_domain
        tier_key = tier_key or parsed_tier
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
        "scan_types": {
            "page_scan": bool(row.scan_page),
            "deep_scan": bool(row.scan_deep),
            "tag_scan": bool(row.scan_tag),
        },
        "platforms": normalize_platforms(row.platforms),
        "is_active": bool(row.is_active),
        "sort_order": int(row.sort_order or 0),
        "description": row.description,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }

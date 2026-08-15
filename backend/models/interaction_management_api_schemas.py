"""Pydantic payloads for Interaction Management API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from models.interaction_management import PROFILE_TYPE_DEFAULT, VALID_PROFILE_TYPES


class InteractionDomainCreatePayload(BaseModel):
    key: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    industry: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = Field(default=None, max_length=512)
    is_active: bool = True
    sort_order: int = 0

    @field_validator("key")
    @classmethod
    def normalize_key(cls, value: str) -> str:
        cleaned = value.strip().lower().replace(" ", "_")
        if not cleaned:
            raise ValueError("key is required")
        return cleaned


class InteractionEntryCreatePayload(BaseModel):
    interaction_key: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=128)
    category: Optional[str] = Field(default=None, max_length=128)
    category_key: Optional[str] = Field(default=None, max_length=64)
    is_active: bool = True
    sort_order: int = 0
    description: Optional[str] = Field(default=None, max_length=512)
    profile_type: str = PROFILE_TYPE_DEFAULT
    profile_key: str = "default"
    domain_key: Optional[str] = Field(default=None, max_length=64)
    tier_key: Optional[str] = Field(default=None, max_length=32)

    @field_validator("interaction_key")
    @classmethod
    def normalize_key(cls, value: str) -> str:
        cleaned = value.strip().lower().replace(" ", "_")
        if not cleaned:
            raise ValueError("interaction_key is required")
        return cleaned

    @field_validator("profile_type")
    @classmethod
    def validate_profile_type(cls, value: str) -> str:
        cleaned = (value or PROFILE_TYPE_DEFAULT).strip().lower()
        if cleaned == "tier":
            cleaned = "domain"
        if cleaned not in VALID_PROFILE_TYPES:
            raise ValueError(f"profile_type must be one of: {', '.join(sorted(VALID_PROFILE_TYPES))}")
        return cleaned


class InteractionEntryPatchPayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=128)
    category: Optional[str] = Field(default=None, max_length=128)
    category_key: Optional[str] = Field(default=None, max_length=64)
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=512)


class InteractionMoveTierPayload(BaseModel):
    tier_key: str = Field(..., min_length=1, max_length=32)

    @field_validator("tier_key")
    @classmethod
    def normalize_tier_key(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if not cleaned:
            raise ValueError("tier_key is required")
        return cleaned


class InteractionMoveCategoryTierPayload(BaseModel):
    """Move every interaction in a category from one tier catalog to another."""

    category_key: str = Field(..., min_length=1, max_length=64)
    from_tier_key: str = Field(..., min_length=1, max_length=32)
    tier_key: str = Field(..., min_length=1, max_length=32)

    @field_validator("category_key")
    @classmethod
    def normalize_category_key(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if not cleaned:
            raise ValueError("category_key is required")
        return cleaned

    @field_validator("from_tier_key", "tier_key")
    @classmethod
    def normalize_tier_fields(cls, value: str) -> str:
        cleaned = (value or "").strip().lower()
        if not cleaned:
            raise ValueError("tier key is required")
        return cleaned


class InteractionBulkSavePayload(BaseModel):
    profile_type: str = PROFILE_TYPE_DEFAULT
    profile_key: str = "default"
    entries: List[Dict[str, Any]] = Field(default_factory=list)

    @field_validator("profile_type")
    @classmethod
    def validate_profile_type(cls, value: str) -> str:
        cleaned = (value or PROFILE_TYPE_DEFAULT).strip().lower()
        if cleaned == "tier":
            cleaned = "domain"
        if cleaned not in VALID_PROFILE_TYPES:
            raise ValueError(f"profile_type must be one of: {', '.join(sorted(VALID_PROFILE_TYPES))}")
        return cleaned

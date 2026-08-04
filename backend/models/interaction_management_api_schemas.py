"""Pydantic payloads for Interaction Management API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from models.interaction_management import (
    DEFAULT_PLATFORMS,
    PROFILE_TYPE_DEFAULT,
    VALID_PLATFORMS,
    VALID_PROFILE_TYPES,
)


class ScanTypesPayload(BaseModel):
    page_scan: bool = True
    deep_scan: bool = True
    tag_scan: bool = True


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
    scan_types: ScanTypesPayload = Field(default_factory=ScanTypesPayload)
    platforms: List[str] = Field(default_factory=lambda: list(DEFAULT_PLATFORMS))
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

    @field_validator("platforms")
    @classmethod
    def validate_platforms(cls, value: List[str]) -> List[str]:
        cleaned = [str(item).strip() for item in value if str(item).strip() in VALID_PLATFORMS]
        return cleaned or list(DEFAULT_PLATFORMS)


class InteractionEntryPatchPayload(BaseModel):
    name: Optional[str] = Field(default=None, max_length=128)
    category: Optional[str] = Field(default=None, max_length=128)
    category_key: Optional[str] = Field(default=None, max_length=64)
    scan_types: Optional[ScanTypesPayload] = None
    platforms: Optional[List[str]] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None
    description: Optional[str] = Field(default=None, max_length=512)

    @field_validator("platforms")
    @classmethod
    def validate_platforms(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        cleaned = [str(item).strip() for item in value if str(item).strip() in VALID_PLATFORMS]
        return cleaned or list(DEFAULT_PLATFORMS)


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

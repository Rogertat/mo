"""ORM models for Settings → White Labeling."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column, Text, UniqueConstraint
from sqlmodel import Field, JSON, SQLModel

from models.base import utc_now


class WhiteLabelConfigDB(SQLModel, table=True):
    """Single active white-label configuration row (versioned JSON payload).

    Assets are stored on disk; ``config_json`` holds brand/theme/layout/locale
    settings plus asset metadata (paths, content types). Schema version allows
    additive expansion without redesigning the table.
    """

    __tablename__ = "white_label_configs"
    __table_args__ = (UniqueConstraint("slot", name="uq_white_label_slot"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    # Always "active" for the live config; reserved for future multi-tenant slots.
    slot: str = Field(default="active", max_length=64, index=True)
    schema_version: int = Field(default=1, index=True)
    config_json: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    notes: Optional[str] = Field(default=None, sa_column=Column(Text))
    updated_at: datetime = Field(default_factory=utc_now, index=True)
    updated_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    updated_by_email: Optional[str] = Field(default=None, max_length=255)

    class Config:
        from_attributes = True

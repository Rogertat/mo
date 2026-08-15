from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class AuditInteractionFilterKeyDB(SQLModel, table=True):
    """Master registry of interaction filter keys with category taxonomy grouping."""

    __tablename__ = "audit_interaction_filter_keys"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=32, unique=True, index=True)
    label: str = Field(max_length=128)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    engine_gate: Optional[str] = Field(default=None, max_length=64)
    taxonomy_category_key: Optional[str] = Field(default=None, max_length=64, index=True)
    taxonomy_category_label: Optional[str] = Field(default=None, max_length=128)
    taxonomy_category_sort_order: int = Field(default=0)
    execution_profile: Optional[str] = Field(default=None, max_length=16)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Config:
        from_attributes = True

class AuditInteractionFilterMappingDB(SQLModel, table=True):
    """Resolver mappings from engine facts to interaction filter keys."""

    __tablename__ = "audit_interaction_filter_mappings"
    __table_args__ = (
        UniqueConstraint(
            "mapping_kind",
            "source_key",
            "target_key",
            "canonical_trigger",
            name="uq_audit_interaction_filter_mapping",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    mapping_kind: str = Field(max_length=64, index=True)
    source_key: str = Field(max_length=128, index=True)
    target_key: Optional[str] = Field(default=None, max_length=32)
    canonical_trigger: Optional[str] = Field(default=None, max_length=64)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True


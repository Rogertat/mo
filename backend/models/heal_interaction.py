from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class HealInteractionMappingDB(SQLModel, table=True):
    """
    Configurable heal interaction mappings (instance-agnostic).

    mapping_kind values:
      - interaction_trigger: source_key=interaction, canonical_trigger=token
      - issue_type_to_interaction: source_key=issue_type, target_key=interaction
      - form_phase_trigger: source_key=phase_key, canonical_trigger=token
      - path_root_to_interaction: source_key=path_root, target_key=interaction
      - scenario_issue_type: source_key=scenario_id, target_key=issue_type
      - infrastructure_scenario: source_key=scenario_id
      - interaction_requires_rules: source_key=interaction
      - interaction_requires_data_layer: source_key=interaction
    """

    __tablename__ = "heal_interaction_mappings"
    __table_args__ = (
        UniqueConstraint(
            "mapping_kind",
            "source_key",
            "target_key",
            "canonical_trigger",
            name="uq_heal_interaction_mapping",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    mapping_kind: str = Field(max_length=64, index=True)
    source_key: str = Field(max_length=128, index=True)
    target_key: Optional[str] = Field(default=None, max_length=128)
    canonical_trigger: Optional[str] = Field(default=None, max_length=64)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True


from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class TrackingBlueprintDB(SQLModel, table=True):
    """
    Prescriptive tracking contract templates per interaction subtype and platform.

    Maps interaction_filter_key + platform → event, datalayer root, fields, heal metadata.
    """

    __tablename__ = "tracking_blueprint_registry"
    __table_args__ = (
        UniqueConstraint(
            "interaction_filter_key",
            "platform",
            name="uq_tracking_blueprint_key_platform",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    interaction_filter_key: str = Field(max_length=32, index=True)
    platform: str = Field(max_length=32, index=True)
    label: str = Field(max_length=128)
    coarse_interaction: str = Field(max_length=32)
    datalayer_event_name: str = Field(max_length=128)
    datalayer_root: str = Field(max_length=64)
    event_trigger_type: str = Field(max_length=32)
    beacon_type: Optional[str] = Field(default=None, max_length=16)
    required_fields: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    optional_fields: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    field_bindings: Dict[str, str] = Field(default_factory=dict, sa_column=Column(JSON))
    dimension_mappings: List[Dict] = Field(default_factory=list, sa_column=Column(JSON))
    scenario_id: Optional[str] = Field(default=None, max_length=64)
    issue_types: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True


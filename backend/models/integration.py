from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class IntegrationSettingDB(SQLModel, table=True):
    """
    Key-value style integration settings persisted from Settings UI.
    Currently used for the Web Proxy enable/disable toggle.
    """

    __tablename__ = "integration_settings"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=100, unique=True, index=True)
    is_enabled: bool = Field(default=False)
    proxy_entries: Optional[str] = Field(default=None, sa_column=Column(Text))
    # Generic per-integration settings payload (JSON). Used for non-proxy settings.
    settings_json: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utc_now, index=True)
    updated_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    updated_by_email: Optional[str] = Field(default=None, max_length=255)


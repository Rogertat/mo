"""ORM models for Configuration → App Integrations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column, Text, UniqueConstraint
from sqlmodel import Field, JSON, SQLModel

from models.base import utc_now


class AppIntegrationConnectionDB(SQLModel, table=True):
    """Persisted connection + credentials for a third-party integration."""

    __tablename__ = "app_integration_connections"
    __table_args__ = (UniqueConstraint("integration_key", name="uq_app_integration_key"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    integration_key: str = Field(max_length=64, index=True)
    # connected | disconnected | pending | disabled
    status: str = Field(default="disconnected", max_length=32, index=True)
    # Full credential / config payload (secrets stored server-side; never echoed raw).
    credentials_json: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    meta_json: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    last_synced_at: Optional[datetime] = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=utc_now, index=True)
    updated_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    updated_by_email: Optional[str] = Field(default=None, max_length=255)

    class Config:
        from_attributes = True


class AppIntegrationLogDB(SQLModel, table=True):
    """Connection attempt / lifecycle logs for integrations."""

    __tablename__ = "app_integration_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    integration_key: str = Field(max_length=64, index=True)
    # error | success | warn | info
    level: str = Field(default="info", max_length=16, index=True)
    message: str = Field(sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utc_now, index=True)
    created_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")

    class Config:
        from_attributes = True

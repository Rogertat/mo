from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class ActivityLogDB(SQLModel, table=True):
    """
    Global activity log for user/admin actions (Settings + Projects, etc.).
    Kept intentionally small and JSON-backed for flexible details payloads.
    """

    __tablename__ = "activity_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)

    actor_user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    actor_email: Optional[str] = Field(default=None, max_length=255, index=True)

    category: str = Field(max_length=50, index=True)  # auth | user | project | audit | deploy | validate | integration
    action: str = Field(max_length=80, index=True)  # stable action code (e.g., AUTH_LOGIN, PROJECT_CREATE)
    description: str = Field(max_length=500, index=True)

    details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))


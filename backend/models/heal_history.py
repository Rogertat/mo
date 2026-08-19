from sqlmodel import SQLModel, Field, Column, JSON
from typing import Optional, List, Dict, Any
from datetime import datetime

from models.base import utc_now


class ProjectHealRollbackHistoryDB(SQLModel, table=True):
    """Append-only Heal and Rollback history, scoped to a single project."""

    __tablename__ = "project_heal_rollback_history"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    config_id: Optional[int] = Field(default=None, foreign_key="autotag_configure.id")
    platform: str = Field(max_length=32)
    action: str = Field(max_length=32, index=True)
    status: str = Field(max_length=32, index=True)
    implementation_id: Optional[str] = Field(default=None, max_length=128, index=True)
    actor_user_id: Optional[int] = Field(default=None)
    actor_email: Optional[str] = Field(default=None, max_length=255)
    row_keys: Optional[List[Any]] = Field(default=None, sa_column=Column(JSON))
    scenario_ids: Optional[List[Any]] = Field(default=None, sa_column=Column(JSON))
    execution_details: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    page_url: Optional[str] = Field(default=None, max_length=2048)
    created_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True

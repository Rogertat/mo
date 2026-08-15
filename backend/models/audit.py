from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now


PROJECTS_ID = "projects.id"

class AuditDB(SQLModel, table=True):
    """Audit table for tracking project audits"""
    __tablename__ = "audits"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key=PROJECTS_ID, index=True)
    project_name: Optional[str] = Field(default=None, max_length=255)
    analytics_tool: Optional[str] = Field(default=None, max_length=100)
    platform: Optional[str] = Field(default=None, max_length=100)
    audit_date: Optional[datetime] = Field(default=None)
    tag_health: Optional[str] = Field(default=None, max_length=50)  # e.g., "Good", "Poor", "Critical"
    status: Optional[str] = Field(default="pending", max_length=50)  # e.g., "pending", "completed", "failed"
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: Optional[datetime] = Field(default=None)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audits")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AuditDB(id={self.id}, project_id={self.project_id}, status={self.status})>"
    
    def __str__(self):
        return f"Audit {self.id} for Project {self.project_id}"

class AuditScheduleDB(SQLModel, table=True):
    """Audit controller schedule table for one-time and recurring runs."""
    __tablename__ = "audit_schedules"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key=PROJECTS_ID, index=True)
    target_url: str = Field(max_length=500)
    target_urls_json: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    audit_type: str = Field(default="launch", max_length=50)
    audit_depth: str = Field(default="single", max_length=50)
    # Explicit scan type: page_scan | tag_scan | deep_scan (optional for legacy rows).
    scan_type: Optional[str] = Field(default=None, max_length=50)
    # Last audit session triggered by this schedule (for result deep-links).
    last_audit_session_id: Optional[str] = Field(default=None, max_length=100)

    # once | interval_days
    schedule_type: str = Field(default="once", max_length=20)
    run_at: Optional[datetime] = Field(default=None, index=True)
    interval_days: Optional[int] = Field(default=None)
    next_run_at: Optional[datetime] = Field(default=None, index=True)
    last_run_at: Optional[datetime] = Field(default=None)
    last_status: Optional[str] = Field(default=None, max_length=50)
    interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    is_active: bool = Field(default=True, index=True)
    created_date: datetime = Field(default_factory=utc_now, index=True)
    updated_date: Optional[datetime] = Field(default=None)

    def __repr__(self) -> str:
        return f"<AuditScheduleDB(id={self.id}, project_id={self.project_id}, type={self.schedule_type}, active={self.is_active})>"

# AuditLog model

class AuditLogDB(SQLModel, table=True):
    """AuditLog table for storing detailed audit analysis results"""
    __tablename__ = "audit_logs"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key=PROJECTS_ID, index=True)
    project_name: Optional[str] = Field(default=None, max_length=255)
    tag_detected: Optional[str] = Field(default=None, max_length=1000)  # Comma-separated tags or JSON
    issues_found: Optional[str] = Field(default=None, max_length=1000)  # Comma-separated issues or JSON
    score: Optional[float] = Field(default=None)  # Audit score (0-100)
    full_analysis: Optional[Dict] = Field(default=None, sa_column=Column(JSON))  # Full analysis in JSON format
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: Optional[datetime] = Field(default=None)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audit_logs")

class AuditSessionLogDB(SQLModel, table=True):
    """Real-time audit session logs for live monitoring"""
    __tablename__ = "audit_session_logs"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    audit_session_id: str = Field(max_length=255, index=True)
    project_id: Optional[int] = Field(foreign_key=PROJECTS_ID, index=True)
    level: str = Field(max_length=20)  # INFO, WARN, ERROR, SUCCESS
    message: str = Field(max_length=1000)
    url: Optional[str] = Field(max_length=500, default=None)
    # Optional structured payload for richer UI logs (stored as JSON in DB)
    data: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audit_session_logs")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AuditLogDB(id={self.id}, project_id={self.project_id}, score={self.score})>"
    
    def __str__(self):
        return f"AuditLog {self.id} for Project {self.project_id}"

# Analytics Presence Audit Models


from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint, Index
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class ProjectDB(SQLModel, table=True):
    __tablename__ = "projects"
    __table_args__ = (
        # owner is TEXT in some DBs — mysql_length keeps the composite index valid
        Index(
            "idx_projects_active_owner",
            "is_active",
            "owner",
            mysql_length={"owner": 191},
        ),
        Index("idx_projects_active_xdr", "is_active", "xdr_status"),
        Index(
            "idx_projects_active_xdr_tagxpert",
            "is_active",
            "xdr_status",
            "tagxpert_status",
        ),
        Index("idx_projects_active_validate", "is_active", "validate_status"),
        Index("idx_projects_active_created", "is_active", "created_date"),
    )
    
    id: Optional[int] = Field(default=None, primary_key=True)
    title: Optional[str] = Field(default=None, max_length=255)
    # Do not put index=True on owner: production column is TEXT and needs prefix length
    owner: Optional[str] = Field(default="Ganesh", max_length=100)
    created_date: datetime = Field(default_factory=utc_now, index=True)
    xdr_status: int = Field(default=50, index=True)
    tagxpert_status: int = Field(default=50, index=True)
    validate_status: int = Field(default=0, index=True)
    project_type: Optional[str] = Field(default=None, max_length=50)
    project_name: Optional[str] = Field(default=None, max_length=255)
    project_description: Optional[str] = Field(default=None, max_length=1000)
    project_industry: Optional[str] = Field(default=None, max_length=100)
    project_platform: Optional[str] = Field(default=None, max_length=100)
    project_domain_url: Optional[str] = Field(default=None, max_length=255)  # Production URL
    project_dev_url: Optional[str] = Field(default=None, max_length=255)  # Dev URL
    project_qa_url: Optional[str] = Field(default=None, max_length=255)  # QA URL
    project_environment: Optional[str] = Field(default=None, max_length=50)  # Deprecated - kept for backward compatibility
    project_analytics_tool: Optional[str] = Field(default=None, max_length=100)
    project_detected_tools: Optional[str] = Field(default=None, max_length=255)
    project_industry_id: Optional[int] = Field(default=None, foreign_key="industries.id")
    tag_management_type: Optional[str] = Field(default="Manual", max_length=100)
    is_active: bool = Field(default=True, index=True)
    
    # New JSON columns for xrapper
    xdr_excel_json: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    datalayer_json: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    
    
    # Relationships
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="project")
    industry: Optional["Industry"] = Relationship(back_populates="projects")
    autotag_configs: List["AutotagDB"] = Relationship(back_populates="project")
    audits: List["AuditDB"] = Relationship(back_populates="project")
    audit_logs: List["AuditLogDB"] = Relationship(back_populates="project")
    audit_session_logs: List["AuditSessionLogDB"] = Relationship(back_populates="project")
    analytics_presence_audits: List["AnalyticsPresenceAuditDB"] = Relationship(back_populates="project")
    # autotag_configures: List["AutotagConfigureDB"] = Relationship(back_populates="project")
    
    complete_details: Optional["ProjectCompleteDetailsDB"] = Relationship(
        back_populates="project",
        sa_relationship_kwargs={"uselist": False}
    )

    def __str__(self):
        return self.title or f"Project {self.id}"

# Goal model

class ProjectCompleteDetailsDB(SQLModel, table=True):
    __tablename__ = "project_complete_details"
    __table_args__ = (
        Index(
            "idx_project_complete_details_active_project",
            "is_active",
            "project_id",
        ),
    )
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    project_title: str
    project_data: Optional[Dict] = Field(
        default=None, 
        sa_column=Column(JSON)
    )
    project_details: Optional[Dict] = Field(
        default=None, 
        sa_column=Column(JSON)
    )
    created_date: Optional[datetime] = Field(default_factory=utc_now)
    updated_date: Optional[datetime] = Field(default=None) 
    is_active: bool = Field(default=True, index=True)
    project: Optional["ProjectDB"] = Relationship(back_populates="complete_details")


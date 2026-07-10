from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class ProjectDB(SQLModel, table=True):
    __tablename__ = "projects"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    title: Optional[str] = Field(default=None, max_length=255)
    owner: Optional[str] = Field(default="Ganesh", max_length=100)
    created_date: datetime = Field(default_factory=utc_now)
    xdr_status: int = Field(default=50)
    tagxpert_status: int = Field(default=50)
    validate_status: int = Field(default=0)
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
    is_active: bool = Field(default=True)
    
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
    is_active: bool = Field(default=True)
    project: Optional["ProjectDB"] = Relationship(back_populates="complete_details")


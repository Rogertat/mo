from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint, Index
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class AutotagDB(SQLModel, table=True):
    """Autotag configuration table"""
    __tablename__ = "autotag"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    property_id: Optional[str] = Field(default=None)
    company_id: Optional[str] = Field(default=None)
    name: str
    description: Optional[str] = Field(default=None)
    is_active: bool = Field(default=True)
    
    # Adobe Authentication fields
    ims: Optional[str] = Field(default=None, max_length=255)
    client_id: Optional[str] = Field(default=None, max_length=255)
    client_secret: Optional[str] = Field(default=None, max_length=255)
    scopes: Optional[str] = Field(default=None, max_length=1000)
    
    # Report Suite configuration
    report_suite_dev: Optional[str] = Field(default=None, max_length=255)
    report_suite_staging: Optional[str] = Field(default=None, max_length=255)
    report_suite_prod: Optional[str] = Field(default=None, max_length=255)
    
    # Extension IDs
    extension_id: Optional[str] = Field(default=None)
    analytics_extension_id: Optional[str] = Field(default=None)
    plugins_extension_id: Optional[str] = Field(default=None)
    datalayer_extension_id: Optional[str] = Field(default=None)
    
    # Process status
    status: str = Field(default="pending")  # pending, running, completed, failed
    progress: int = Field(default=0)
    
    # Session data
    report_suites: Optional[str] = Field(default=None)  # JSON string
    bearer_token: Optional[str] = Field(default=None)
    org_id: Optional[str] = Field(default=None)
    
    # Process tracking
    data_elements_created: bool = Field(default=False)
    rules_created: bool = Field(default=False)
    logs: Optional[str] = Field(default=None)  # JSON string for log entries
    
    # New fields for script data and implementation statistics
    environment_id: Optional[str] = Field(default=None, max_length=255)
    environment_name: Optional[str] = Field(default=None, max_length=255)
    environment_stage: Optional[str] = Field(default=None, max_length=50)
    library_url: Optional[str] = Field(default=None)
    head_tag_script: Optional[str] = Field(default=None)
    data_elements_count: int = Field(default=0)
    rules_count: int = Field(default=0)
    script_async: bool = Field(default=True)
    implementation_completed_at: Optional[datetime] = Field(default=None)
    script_extracted: bool = Field(default=False)
    
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="autotag_configs")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AutotagDB(id={self.id}, project_id={self.project_id}, name='{self.name}')>"
    
    def __str__(self):
        return f"Autotag Config {self.id} for Project {self.project_id}"

# Add this new model after the existing AutotagDB model

class AutotagConfigureDB(SQLModel, table=True):
    """Autotag configure table for storing configuration details"""
    __tablename__ = "autotag_configure"
    __table_args__ = (
        Index(
            "idx_autotag_configure_status_project",
            "auto_tag_status",
            "project_id",
        ),
    )
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    auto_tag_schema_details: Optional[str] = Field(default=None)  # JSON string
    auto_tag_project_details: Optional[str] = Field(default=None)  # JSON string
    auto_tag_status: str = Field(default="pending", index=True)  # pending, running, completed, failed
    implementation_id: Optional[str] = Field(default=None)
    implementation_results: Optional[str] = Field(default=None)  # JSON string
    implementation_logs: Optional[str] = Field(default="[]")  # JSON string for log entries
    error_details: Optional[str] = Field(default=None)  # JSON string
    adobe_credentials: Optional[str] = Field(default=None)  # JSON string
    library_id: Optional[str] = Field(default=None)
    build_id: Optional[str] = Field(default=None)
    build_status: str = Field(default="pending")
    deployment_status: str = Field(default="pending")
    library_url: Optional[str] = Field(default=None)
    
    # New fields for script data and implementation statistics
    environment_details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    head_tag_scripts: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    data_elements_count: int = Field(default=0)
    rules_count: int = Field(default=0)
    extensions_count: int = Field(default=0)
    environments_created: int = Field(default=0)
    script_data: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    completion_details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    # Relationship
    # project: Optional["ProjectDB"] = Relationship(back_populates="autotag_configures")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AutotagConfigureDB(id={self.id}, project_id={self.project_id}, status={self.auto_tag_status})>"
    
    def __str__(self):
        return f"AutotagConfigure {self.id} for Project {self.project_id}"


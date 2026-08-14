from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime



LABEL_PROJECT_ID = "Project ID"

class AuditBase(BaseModel):
    project_id: int = Field(..., description=LABEL_PROJECT_ID)
    project_name: Optional[str] = Field(None, max_length=255, description="Project name")
    analytics_tool: Optional[str] = Field(None, max_length=100, description="Analytics tool used")
    platform: Optional[str] = Field(None, max_length=100, description="Platform (Web, Mobile, etc.)")
    audit_date: Optional[datetime] = Field(None, description="Date when audit was performed")
    tag_health: Optional[str] = Field(None, max_length=50, description="Tag health status")
    status: Optional[str] = Field("pending", max_length=50, description="Audit status")

class AuditCreate(AuditBase):
    pass

class AuditUpdate(BaseModel):
    project_id: Optional[int] = None
    project_name: Optional[str] = Field(None, max_length=255)
    analytics_tool: Optional[str] = Field(None, max_length=100)
    platform: Optional[str] = Field(None, max_length=100)
    audit_date: Optional[datetime] = None
    tag_health: Optional[str] = Field(None, max_length=50)
    status: Optional[str] = Field(None, max_length=50)

class Audit(AuditBase):
    id: int
    created_date: datetime
    updated_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class AuditScheduleBase(BaseModel):
    project_id: int = Field(..., description=LABEL_PROJECT_ID)
    target_url: str = Field(..., max_length=500, description="Target URL for scheduled audit")
    target_urls: Optional[List[str]] = Field(None, description="Optional explicit URL list for scheduled re-audit")
    audit_type: str = Field("launch", max_length=50, description="Audit type: launch | aep_websdk | gtm")
    audit_depth: str = Field("single", max_length=50, description="Audit depth: single, 10, 25, 50, 100, all")
    scan_type: Optional[str] = Field(
        None,
        max_length=50,
        description="Explicit scan type: page_scan | tag_scan | deep_scan",
    )
    interaction_scope: Optional[List[str]] = Field(
        None,
        description="Interaction filter keys selected for page/deep scheduled audits",
    )
    schedule_type: str = Field(..., max_length=20, description="Schedule type: once | interval_days")
    run_at: Optional[datetime] = Field(None, description="UTC date-time for one-time schedule")
    interval_days: Optional[int] = Field(None, ge=1, description="Interval in days for recurring schedule")

class AuditScheduleCreate(AuditScheduleBase):
    # Phase 03: required on create (legacy nulls remain only for older rows).
    scan_type: str = Field(
        ...,
        max_length=50,
        description="Required scan type: page_scan | tag_scan | deep_scan",
    )

class AuditScheduleUpdate(BaseModel):
    target_url: Optional[str] = Field(None, max_length=500)
    target_urls: Optional[List[str]] = Field(None, description="Optional explicit URL list for scheduled re-audit")
    audit_type: Optional[str] = Field(None, max_length=50)
    audit_depth: Optional[str] = Field(None, max_length=50)
    # When provided, must be a non-empty valid scan_type (cannot clear).
    scan_type: Optional[str] = Field(None, max_length=50)
    interaction_scope: Optional[List[str]] = Field(None)
    schedule_type: Optional[str] = Field(None, max_length=20)
    run_at: Optional[datetime] = None
    interval_days: Optional[int] = Field(None, ge=1)
    is_active: Optional[bool] = None

class AuditSchedule(AuditScheduleBase):
    id: int
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    last_audit_session_id: Optional[str] = None
    is_active: bool = True
    created_date: datetime
    updated_date: Optional[datetime] = None

    class Config:
        from_attributes = True

class AuditLogBase(BaseModel):
    project_id: int = Field(..., description=LABEL_PROJECT_ID)
    project_name: Optional[str] = Field(None, max_length=255, description="Project name")
    tag_detected: Optional[str] = Field(None, max_length=1000, description="Tags detected during audit")
    issues_found: Optional[str] = Field(None, max_length=1000, description="Issues found during audit")
    score: Optional[float] = Field(None, ge=0, le=100, description="Audit score (0-100)")
    full_analysis: Optional[Dict] = Field(None, description="Full analysis results in JSON format")

class AuditLogCreate(AuditLogBase):
    pass

class AuditLogUpdate(BaseModel):
    project_id: Optional[int] = None
    project_name: Optional[str] = Field(None, max_length=255)
    tag_detected: Optional[str] = Field(None, max_length=1000)
    issues_found: Optional[str] = Field(None, max_length=1000)
    score: Optional[float] = Field(None, ge=0, le=100)
    full_analysis: Optional[Dict] = None

class AuditLog(AuditLogBase):
    id: int
    created_date: datetime
    updated_date: Optional[datetime] = None

    class Config:
        from_attributes = True


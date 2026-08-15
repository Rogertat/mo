from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


class ProjectBase(BaseModel):
    title: str
    owner: Optional[str] = "Ganesh"
    xdr_status: Optional[int] = 0
    tagxpert_status: Optional[int] = 0
    validate_status: Optional[int] = 0
    project_type: Optional[str] = "general"
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    project_industry: Optional[str] = None
    project_platform: Optional[str] = None
    project_domain_url: Optional[str] = None  # Production URL
    project_dev_url: Optional[str] = None  # Dev URL
    project_qa_url: Optional[str] = None  # QA URL
    project_environment: Optional[str] = None  # Deprecated - kept for backward compatibility
    project_analytics_tool: Optional[str] = None
    project_detected_tools: Optional[str] = None
    tag_management_type: Optional[str] = "Manual"
    is_active: Optional[bool] = None

class ProjectCreate(ProjectBase):
    is_active: Optional[bool] = True
    project_industry_id: Optional[int] = None

class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    owner: Optional[str] = None
    xdr_status: Optional[int] = None
    tagxpert_status: Optional[int] = None
    validate_status: Optional[int] = None
    project_type: Optional[str] = None
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    project_industry: Optional[str] = None
    project_platform: Optional[str] = None
    project_domain_url: Optional[str] = None  # Production URL
    project_dev_url: Optional[str] = None  # Dev URL
    project_qa_url: Optional[str] = None  # QA URL
    project_environment: Optional[str] = None  # Deprecated - kept for backward compatibility
    project_analytics_tool: Optional[str] = None
    project_detected_tools: Optional[str] = None
    tag_management_type: Optional[str] = None
    is_active: Optional[bool] = None
    xdr_excel_json: Optional[Dict] = None
    datalayer_json: Optional[Dict] = None

class Project(ProjectBase):
    id: int
    created_date: str
    
    class Config:
        from_attributes = True

# Base model for common category items

class ProjectStatusUpdate(BaseModel):
    is_active: bool = Field(..., description="Active status - if false, will reset/clear project data")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_active": False  # Changed from false to False
            }
        }

# Xrapper API schemas


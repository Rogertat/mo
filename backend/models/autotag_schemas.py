from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


class AutotagBase(BaseModel):
    project_id: Optional[int] = None
    ims: str = Field(..., min_length=1, max_length=255)
    client_id: str = Field(..., min_length=1, max_length=255)
    client_secret: str = Field(..., min_length=1, max_length=255)
    scopes: str = Field(..., min_length=1, max_length=1000)
    company_id: str = Field(..., min_length=1, max_length=255)
    property_id: str = Field(..., min_length=1, max_length=255)
    report_suite_dev: str = Field(..., min_length=1, max_length=255)
    report_suite_staging: str = Field(..., min_length=1, max_length=255)
    report_suite_prod: str = Field(..., min_length=1, max_length=255)
    is_active: Optional[bool] = True
    name: Optional[str] = Field(default="Auto-Tag Configuration")
    description: Optional[str] = None
    extension_id: Optional[str] = None
    analytics_extension_id: Optional[str] = None
    plugins_extension_id: Optional[str] = None
    datalayer_extension_id: Optional[str] = None
    
    # New fields for script data and implementation statistics
    environment_id: Optional[str] = None
    environment_name: Optional[str] = None
    environment_stage: Optional[str] = None
    library_url: Optional[str] = None
    head_tag_script: Optional[str] = None
    data_elements_count: Optional[int] = 0
    rules_count: Optional[int] = 0
    script_async: Optional[bool] = True
    implementation_completed_at: Optional[datetime] = None
    script_extracted: Optional[bool] = False

class AutotagCreate(AutotagBase):
    pass

class AutotagUpdate(BaseModel):
    project_id: Optional[int] = None
    ims: Optional[str] = Field(None, min_length=1, max_length=255)
    client_id: Optional[str] = Field(None, min_length=1, max_length=255)
    client_secret: Optional[str] = Field(None, min_length=1, max_length=255)
    scopes: Optional[str] = Field(None, min_length=1, max_length=1000)
    company_id: Optional[str] = Field(None, min_length=1, max_length=255)
    property_id: Optional[str] = Field(None, min_length=1, max_length=255)
    report_suite_dev: Optional[str] = Field(None, min_length=1, max_length=255)
    report_suite_staging: Optional[str] = Field(None, min_length=1, max_length=255)
    report_suite_prod: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None
    name: Optional[str] = None
    description: Optional[str] = None
    extension_id: Optional[str] = None
    analytics_extension_id: Optional[str] = None
    plugins_extension_id: Optional[str] = None
    datalayer_extension_id: Optional[str] = None
    
    # New fields for script data and implementation statistics
    environment_id: Optional[str] = None
    environment_name: Optional[str] = None
    environment_stage: Optional[str] = None
    library_url: Optional[str] = None
    head_tag_script: Optional[str] = None
    data_elements_count: Optional[int] = None
    rules_count: Optional[int] = None
    script_async: Optional[bool] = None
    implementation_completed_at: Optional[datetime] = None
    script_extracted: Optional[bool] = None

class Autotag(AutotagBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class XrapperUpdateRequest(BaseModel):
    project_id: Optional[int] = Field(None, description="Project ID to update")
    project_title: Optional[str] = Field(None, description="Project title")
    website_url: Optional[str] = Field(None, description="Target website URL for Xrapper processing")
    events: Optional[List[Dict]] = Field(None, description="Events array with form, search, and CTA events")
    xdr_excel_json: Optional[Dict] = Field(None, description="XDR Excel JSON data")
    datalayer_json: Optional[Dict] = Field(None, description="Data layer JSON data")
    
    class Config:
        json_schema_extra = {
            "example": {
                "project_title": "xera bank punjab",
                "events": [
                    {
                        "form": {
                            "name": "<Form Name>",
                            "category": "<Form Category>",
                            "validationError": "<Validation Error Name with Field Name>",
                            "fieldAbandonment": "<Field Abandonment>",
                            "applicationStatus": "<Application Status>"
                        },
                        "event": "formLoad",
                        "label": "Form Load"
                    },
                    {
                        "cta": {
                            "slot": "<Internal Campaign Slot>",
                            "title": "<Internal Campaign Title>",
                            "ctaText": "<Internal Campaign CTA Text>",
                            "category": "<Internal Campaign Category>"
                        },
                        "event": "internalcampaignClick",
                        "label": "Internal Campaign Click"
                    }
                ]
            }
        }

# Auto-tag completion and script management schemas

class AutotagCompletionResponse(BaseModel):
    """Response model for autotag completion status"""
    id: int
    status: str
    environment_id: Optional[str] = None
    environment_name: Optional[str] = None
    environment_stage: Optional[str] = None
    library_url: Optional[str] = None
    head_tag_script: Optional[str] = None
    data_elements_count: int = 0
    rules_count: int = 0
    script_async: bool = True
    implementation_completed_at: Optional[datetime] = None
    script_extracted: bool = False
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": 1,
                "status": "completed",
                "environment_id": "EN8e58983700f644e19bea25be6545ec55",
                "environment_name": "Development",
                "environment_stage": "development",
                "library_url": "https://assets.adobedtm.com/4fa03d1212c6/323316ae27fda/launch-48437b7e5.min.js",
                "head_tag_script": '<script src="https://assets.adobedtm.com/4fa03d1212c6/323316ae27fda/launch-48437b7e5.min.js" async></script>',
                "data_elements_count": 100,
                "rules_count": 50,
                "script_async": True,
                "implementation_completed_at": "2024-01-15T10:30:00Z",
                "script_extracted": True
            }
        }

class AutotagScriptResponse(BaseModel):
    """Response model for autotag script data"""
    environment_details: Optional[Dict] = None
    head_tag_scripts: Optional[Dict] = None
    script_data: Optional[Dict] = None
    completion_details: Optional[Dict] = None
    
    class Config:
        from_attributes = True

class XrapperUpdateResponse(BaseModel):
    status: str = Field(..., description="Response status")
    message: str = Field(..., description="Response message")
    project_id: int = Field(..., description="Updated project ID")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "success",
                "message": "Xrapper updated successfully",
                "project_id": 1
            }
        }

class XrapperGetResponse(BaseModel):
    project_id: int = Field(..., description="Project ID")
    website_url: str = Field(..., description="Target website URL for Xrapper processing")
    xdr_excel_json: Optional[Dict] = Field(None, description="XDR Excel JSON data")
    datalayer_json: Optional[Dict] = Field(None, description="Data layer JSON data")
    
    class Config:
        json_schema_extra = {
            "example": {
                "project_id": 1,
                "website_url": "https://xerabank.xerago.com/",
                "xdr_excel_json": {
                    "goals": [
                        {
                            "goal_id": 1,
                            "goal_name": "Sample Goal",
                            "kpi_categories": []
                        }
                    ],
                    "project_title": "Sample Project"
                },
                "datalayer_json": {
                    "events": [],
                    "variables": [],
                    "context": {}
                }
            }
        }

# Audit Pydantic models


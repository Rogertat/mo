from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime

from services.interaction_discovery.discovery_engine import DEFAULT_DISCOVERY_MODE

# User Pydantic models
class UserBase(BaseModel):
    name: str
    email: EmailStr
    role: str = "admin"

class UserCreate(UserBase):
    password: str

    @field_validator("password")
    @classmethod
    def _password_not_blank(cls, value: str) -> str:
        # A blank password would otherwise reach auth.get_password_hash, which raises
        # ValueError("Password is required") — unhandled in register_user/create_user_admin_only,
        # surfacing as an HTTP 500. Reject it at the request boundary so callers get a clean 422.
        # (Value is returned unchanged; passwords are not stripped/mutated.)
        if value is None or not str(value).strip():
            raise ValueError("Password is required")
        return value

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(UserBase):
    id: int
    created_date: datetime
    is_active: bool = True
    allowed_domain: Optional[str] = None

    class Config:
        from_attributes = True

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    role: Optional[str] = None

class UserStatusUpdate(BaseModel):
    is_active: bool

class BulkDeleteUsersRequest(BaseModel):
    user_ids: List[int] = Field(..., min_length=1)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User
    must_change_password: bool = False

# Metadata models
class Platform(BaseModel):
    id: int
    name: str

class IndustryCreateRequest(BaseModel):
    name: str
    is_active: bool = True

class IndustryResponse(BaseModel):
    id: int
    name: str
    is_active: bool = True
    
class MapGoalIndustryBase(BaseModel):
    goal_id_bigint: int = Field(..., description="Goal ID")
    industry_id_bigint: int = Field(..., description="Industry ID")
    is_active: Optional[bool] = Field(True, description="Whether the mapping is active")

class MapGoalIndustryCreate(MapGoalIndustryBase):
    pass

class MapGoalIndustryUpdate(BaseModel):
    goal_id_bigint: Optional[int] = None
    industry_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapGoalIndustryResponse(MapGoalIndustryBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class GoalIndustryMappingRequest(BaseModel):
    """Request model for adding industries to goals"""
    goal_ids: List[int] = Field(..., description="List of goal IDs", min_length=1)
    industry_ids: List[int] = Field(..., description="List of industry IDs", min_length=1)
    
    class Config:
        json_schema_extra = {
            "example": {
                "goal_ids": [1, 2, 3],
                "industry_ids": [1, 2]
            }
        }

class Environment(BaseModel):
    id: int
    name: str

class AnalyticsTool(BaseModel):
    id: int
    name: str
    
class IndustryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Industry name")
    is_active: Optional[bool] = Field(True, description="Whether the industry is active")
    
class IndustryCreate(IndustryBase):
    # @validator('name')
    def validate_name(cls, v):
        if not v or not v.strip():
            raise ValueError('Industry name cannot be empty')
        return v.strip().title()

class IndustryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    is_active: Optional[bool] = None
    
    # @validator('name')
    def validate_name(cls, v):
        if v is not None:
            if not v or not v.strip():
                raise ValueError('Industry name cannot be empty')
            return v.strip().title()
        return v

class IndustryResponse(IndustryBase):
    id: int
    
    class Config:
        from_attributes = True

# Event Pydantic Models for API
class EventBase(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = True
    Context: Optional[str] = None
    Adobe_Analytics_Name: Optional[str] = None
    Status: Optional[str] = None
    Platforms: Optional[str] = None
    Description: Optional[str] = None
    WhereWhenToSet: Optional[str] = None
    SetExample: Optional[str] = None
    KeyNotes: Optional[str] = None
    Type: Optional[str] = None
    visibility: Optional[str] = None
    tech_spec_trigger: Optional[str] = None
    tech_spec_metric: Optional[str] = None
    tech_spec_dimension: Optional[str] = None
    datalayer_trigger: Optional[str] = None
    datalayer_event_name: Optional[str] = None
    aep_xdm_path: Optional[str] = None
    datalayer_path: Optional[Dict] = None
    unique_event_recording: Optional[str] = None
    event_scope: Optional[str] = None
    event_trigger_type: Optional[str] = None

class EventCreate(EventBase):
    pass

class EventUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    Context: Optional[str] = None
    Adobe_Analytics_Name: Optional[str] = None
    Status: Optional[str] = None
    Platforms: Optional[str] = None
    Description: Optional[str] = None
    WhereWhenToSet: Optional[str] = None
    SetExample: Optional[str] = None
    KeyNotes: Optional[str] = None
    Type: Optional[str] = None
    visibility: Optional[str] = None
    tech_spec_trigger: Optional[str] = None
    tech_spec_metric: Optional[str] = None
    tech_spec_dimension: Optional[str] = None
    datalayer_trigger: Optional[str] = None
    datalayer_event_name: Optional[str] = None
    aep_xdm_path: Optional[str] = None
    datalayer_path: Optional[Dict] = None
    unique_event_recording: Optional[str] = None
    event_scope: Optional[str] = None
    event_trigger_type: Optional[str] = None

class Event(EventBase):
    id: int
    
    class Config:
        from_attributes = True

# Project Pydantic models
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
class CategoryBase(BaseModel):
    name: str
    is_active: Optional[bool] = True

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None

class MapGoalKpiBase(BaseModel):
    goal_id_bigint: int
    kpi_id_bigint: int
    is_active: Optional[bool] = True

class MapGoalKpiCreate(MapGoalKpiBase):
    pass

class MapGoalKpiUpdate(BaseModel):
    goal_id_bigint: Optional[int] = None
    kpi_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapGoalKpiCategoryBase(BaseModel):
    goal_id_bigint: int
    kpi_category_id_bigint: int
    is_active: Optional[bool] = True

class MapGoalKpiCategoryCreate(MapGoalKpiCategoryBase):
    pass

class MapGoalKpiCategoryUpdate(BaseModel):
    goal_id_bigint: Optional[int] = None
    kpi_category_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapGoalKpiCategory(MapGoalKpiCategoryBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class MapGoalKpi(MapGoalKpiBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class Category(CategoryBase):
    id: int
    
    class Config:
        from_attributes = True

class MapKpiCategoryKpiBase(BaseModel):
    kpi_category_id_bigint: int
    kpi_id_bigint: int
    is_active: Optional[bool] = True
    kpi_goal_id: int
    

class MapKpiCategoryKpiCreate(MapKpiCategoryKpiBase):
    pass

class MapKpiCategoryKpiUpdate(BaseModel):
    kpi_category_id_bigint: Optional[int] = None
    kpi_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None
    kpi_goal_id: int

class MapKpiCategoryKpi(MapKpiCategoryKpiBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# KPI to Metric models
class MapKpiMetricBase(BaseModel):
    kpi_id_bigint: int
    metric_id_bigint: int
    is_active: Optional[bool] = True

class MapKpiMetricCreate(MapKpiMetricBase):
    pass

class MapKpiMetricUpdate(BaseModel):
    kpi_id_bigint: Optional[int] = None
    metric_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapKpiMetric(MapKpiMetricBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# KPI to Dimension models
class MapKpiDimensionBase(BaseModel):
    kpi_id_bigint: int
    dimension_id_bigint: int
    is_active: Optional[bool] = True

class MapKpiDimensionCreate(MapKpiDimensionBase):
    pass

class MapKpiDimensionUpdate(BaseModel):
    kpi_id_bigint: Optional[int] = None
    dimension_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapKpiDimension(MapKpiDimensionBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# Metric to Event models
class MapMetricEventBase(BaseModel):
    metric_id_bigint: int
    event_id_bigint: int
    is_active: Optional[bool] = True

class MapMetricEventCreate(MapMetricEventBase):
    pass

class MapMetricEventUpdate(BaseModel):
    metric_id_bigint: Optional[int] = None
    event_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapMetricEvent(MapMetricEventBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# Dimension to eVar models
class MapDimensionEvarBase(BaseModel):
    dimension_id_bigint: int
    evar_id_bigint: int
    is_active: Optional[bool] = True

class MapDimensionEvarCreate(MapDimensionEvarBase):
    pass

class MapDimensionEvarUpdate(BaseModel):
    dimension_id_bigint: Optional[int] = None
    evar_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapDimensionEvar(MapDimensionEvarBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# Dimension to Property models
class MapDimensionPropertyBase(BaseModel):
    dimension_id_bigint: int
    property_id_bigint: int
    is_active: Optional[bool] = True

class MapDimensionPropertyCreate(MapDimensionPropertyBase):
    pass

class MapDimensionPropertyUpdate(BaseModel):
    dimension_id_bigint: Optional[int] = None
    property_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapDimensionProperty(MapDimensionPropertyBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class KpiStructuredDetailsBase(BaseModel):
    kpi_id: int
    kpi_name: str
    is_kpi_active: bool
    metric_id: int
    metric_name: str
    is_metric_active: bool
    events_count: int
    dimension_id: int
    dimension_name: str
    is_dimension_active: bool
    evars_count: int
    properties_count: int

class KpiStructuredDetailsCreate(KpiStructuredDetailsBase):
    pass

class KpiStructuredDetails(KpiStructuredDetailsBase):
    id: int
    created_date: Optional[datetime] = None
    updated_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True
        
class MapKpiCategoryKpiCreate(BaseModel):
    kpi_category_id_bigint: int
    kpi_id_bigint: int
    kpi_goal_id: Optional[int] = None
    is_active: bool = True

class MapKpiCategoryKpiUpdate(BaseModel):
    kpi_goal_id: Optional[int] = None
    is_active: Optional[bool] = None
    
class MapGoalKpiCategoryKpiCreate(BaseModel):
    goal_id_bigint: int
    kpi_category_id_bigint: int
    kpi_id_bigint: int
    is_active: Optional[bool] = True

class MapGoalKpiCategoryKpiUpdate(BaseModel):
    is_active: Optional[bool] = None

# Project Complete Details Schemas
class EventDetailsCreate(BaseModel):
    event_id: int
    event_name: str
    event_details: Optional[Dict[str, Any]] = None
    event_scope: Optional[str] = None
    event_trigger_type: Optional[str] = None
    datalayer_event_name: Optional[str] = None
    aep_xdm_path: Optional[str] = None

class PropertyDetailsCreate(BaseModel):
    property_id: int
    property_name: str
    property_details: Optional[Dict[str, Any]] = None

class EvarDetailsCreate(BaseModel):
    evar_id: int
    evar_name: str
    evar_details: Optional[Dict[str, Any]] = None
    data_layer_path: Optional[List[str]] = None

class DimensionDetailsCreate(BaseModel):
    dimension_id: int
    dimension_name: str
    dimension_details: Optional[Dict[str, Any]] = None
    evars: List[EvarDetailsCreate] = []
    properties: List[PropertyDetailsCreate] = []

class MetricDetailsCreate(BaseModel):
    metric_id: int
    metric_name: str
    events: List[EventDetailsCreate] = []

class KpiDetailsCreate(BaseModel):
    kpi_id: int
    kpi_name: str
    metrics: List[MetricDetailsCreate] = []
    dimensions: List[DimensionDetailsCreate] = []

class KpiCategoryDetailsCreate(BaseModel):
    kpi_category_id: int
    kpi_category_name: str
    kpis: List[KpiDetailsCreate] = []

class GoalDetailsCreate(BaseModel):
    goal_id: int
    goal_name: str
    kpi_categories: List[KpiCategoryDetailsCreate] = []

class ProjectCompleteDetailsCreate(BaseModel):
    project_title: str
    project_platform: Optional[str] = None
    project_domain: Optional[str] = None
    goals: List[GoalDetailsCreate] = Field(..., min_length=1, description="List of goals (at least one required)")
    project_details: Optional[Dict[str, Any]] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "project_title": "Test Implementation",
                "project_platform": "web",
                "project_domain": "www.testing15.com",
                "goals": [
                    {
                        "goal_id": 6,
                        "goal_name": "Maximize the percentage of visitors who complete desired actions",
                        "kpi_categories": [
                            {
                                "kpi_category_id": 2,
                                "kpi_category_name": "Conversion",
                                "kpis": [
                                    {
                                        "kpi_id": 9,
                                        "kpi_name": "Conversion Rate",
                                        "metrics": [
                                            {
                                                "metric_id": 10,
                                                "metric_name": "Form Loaded",
                                                "events": [
                                                    {
                                                        "event_id": 1,
                                                        "event_name": "event40",
                                                        "event_details": None,
                                                        "event_scope": "Global",
                                                        "event_trigger_type": "Pageload"
                                                    }
                                                ]
                                            }
                                        ],
                                        "dimensions": [
                                            {
                                                "dimension_id": 6,
                                                "dimension_name": "Form Name",
                                                "dimension_details": None,
                                                "evars": [
                                                    {
                                                        "evar_id": 1,
                                                        "evar_name": "eVar41",
                                                        "evar_details": None,
                                                        "data_layer_path": ["form.name"]
                                                    }
                                                ]
                                            }
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        }

# Add missing response models that are referenced in mapping_routes.py
class ProjectCompleteDetailsBase(BaseModel):
    project_title: str
    project_platform: Optional[str] = None
    project_domain: Optional[str] = None
    project_details: Optional[Dict[str, Any]] = None

class ProjectCompleteDetailsResponse(BaseModel):
    message: str
    project_id: int

class ProjectCompleteDetailsGetResponse(BaseModel):
    project_id: int
    project_title: str
    project_platform: Optional[str] = None
    project_domain: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    created_date: Optional[datetime] = None
    updated_date: Optional[datetime] = None

# Update __all__ to include all new schemas
__all__ = [
    # Base and Create models
    'ProjectCompleteDetailsBase',
    'ProjectCompleteDetailsCreate',
    
    # Response models
    'ProjectCompleteDetailsResponse',
    'ProjectCompleteDetailsGetResponse',
    
    # Detailed schema components
    'EventDetailsCreate',
    'PropertyDetailsCreate',
    'EvarDetailsCreate',
    'DimensionDetailsCreate',
    'MetricDetailsCreate',
    'KpiDetailsCreate',
    'KpiCategoryDetailsCreate',
    'GoalDetailsCreate'
]

class KpiRelationshipRequest(BaseModel):
    kpi_ids: List[int] = Field(..., description="List of KPI IDs to get relationships for")
    is_active: Optional[bool] = Field(default=True, description="Filter for active status")

    class Config:
        json_schema_extra = {
            "example": {
                "kpi_ids": [1, 2, 3],
                "is_active": True
            }
        }
        
# Autotag Pydantic models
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

class ProjectStatusUpdate(BaseModel):
    is_active: bool = Field(..., description="Active status - if false, will reset/clear project data")
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_active": False  # Changed from false to False
            }
        }

# Xrapper API schemas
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
class AuditBase(BaseModel):
    project_id: int = Field(..., description="Project ID")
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
    project_id: int = Field(..., description="Project ID")
    target_url: str = Field(..., max_length=500, description="Target URL for scheduled audit")
    target_urls: Optional[List[str]] = Field(None, description="Optional explicit URL list for scheduled re-audit")
    audit_type: str = Field("launch", max_length=50, description="Audit type: launch | aep_websdk | gtm")
    audit_depth: str = Field("single", max_length=50, description="Audit depth: single, 10, 25, 50, 100, all")
    schedule_type: str = Field(..., max_length=20, description="Schedule type: once | interval_days")
    run_at: Optional[datetime] = Field(None, description="UTC date-time for one-time schedule")
    interval_days: Optional[int] = Field(None, ge=1, description="Interval in days for recurring schedule")

class AuditScheduleCreate(AuditScheduleBase):
    pass

class AuditScheduleUpdate(BaseModel):
    target_url: Optional[str] = Field(None, max_length=500)
    target_urls: Optional[List[str]] = Field(None, description="Optional explicit URL list for scheduled re-audit")
    audit_type: Optional[str] = Field(None, max_length=50)
    audit_depth: Optional[str] = Field(None, max_length=50)
    schedule_type: Optional[str] = Field(None, max_length=20)
    run_at: Optional[datetime] = None
    interval_days: Optional[int] = Field(None, ge=1)
    is_active: Optional[bool] = None

class AuditSchedule(AuditScheduleBase):
    id: int
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_status: Optional[str] = None
    is_active: bool = True
    created_date: datetime
    updated_date: Optional[datetime] = None

    class Config:
        from_attributes = True

# AuditLog Pydantic models
class AuditLogBase(BaseModel):
    project_id: int = Field(..., description="Project ID")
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

# Analytics Presence Audit Pydantic models
class AnalyticsPresenceScenarioBase(BaseModel):
    scenario_id: str = Field(..., max_length=100, description="Scenario identifier (e.g., scenario_1)")
    scenario_title: str = Field(..., max_length=255, description="Human-readable scenario title")
    status: str = Field(..., max_length=20, description="Scenario status (PASS, WARN, FAIL, INFO, UNKNOWN)")
    source_url: Optional[str] = Field(default=None, max_length=500, description="Normalized URL where this scenario was evaluated")
    evidence: Optional[List[str]] = Field(None, description="List of evidence items found")
    details: Optional[str] = Field(None, max_length=1000, description="Detailed description of findings")
    recommendation: Optional[str] = Field(None, max_length=1000, description="Recommendation for improvement")
    interaction_filter_key: Optional[str] = Field(default=None, max_length=32)
    category: Optional[str] = Field(default=None, max_length=128)
    ui_details: Optional[str] = Field(default=None)
    element_metadata: Optional[Dict[str, Any]] = Field(default=None)
    gap_code: Optional[str] = Field(default=None, max_length=64)
    expected_contract: Optional[Dict[str, Any]] = Field(default=None)
    observed_contract: Optional[Dict[str, Any]] = Field(default=None)
    prescriptive_mode: Optional[bool] = Field(default=None)
    gap_details: Optional[List[Union[str, Dict[str, Any]]]] = Field(default=None)

class AnalyticsPresenceScenarioCreate(AnalyticsPresenceScenarioBase):
    audit_id: int = Field(..., description="Parent audit ID")

class AnalyticsPresenceScenarioUpdate(BaseModel):
    scenario_id: Optional[str] = Field(None, max_length=100)
    scenario_title: Optional[str] = Field(None, max_length=255)
    status: Optional[str] = Field(None, max_length=20)
    evidence: Optional[List[str]] = None
    details: Optional[str] = Field(None, max_length=1000)
    recommendation: Optional[str] = Field(None, max_length=1000)

class AnalyticsPresenceScenario(AnalyticsPresenceScenarioBase):
    id: int
    audit_id: int
    created_date: datetime
    
    class Config:
        from_attributes = True

class AnalyticsPresenceAuditBase(BaseModel):
    project_id: int = Field(..., description="Project ID")
    audit_session_id: str = Field(..., max_length=255, description="Unique audit session identifier")
    url: str = Field(..., max_length=500, description="URL that was audited")
    overall_status: str = Field(..., max_length=20, description="Overall audit status (PASS, WARN, FAIL, UNKNOWN)")
    health_score: int = Field(0, ge=0, le=100, description="Health score (0-100)")
    total_scenarios: int = Field(0, ge=0, description="Total number of scenarios tested")
    passed_scenarios: int = Field(0, ge=0, description="Number of scenarios that passed")
    failed_scenarios: int = Field(0, ge=0, description="Number of scenarios that failed")
    warning_scenarios: int = Field(0, ge=0, description="Number of scenarios with warnings")
    evidence_summary: Optional[Dict] = Field(None, description="Summary of evidence found")
    recommendations: Optional[List[str]] = Field(None, description="List of recommendations")
    technical_details: Optional[Dict] = Field(None, description="Technical details and metadata")
    interaction_scope: Optional[List[str]] = Field(None, description="Interaction types selected at audit start")
    show_infrastructure_issues: bool = Field(False, description="Whether infrastructure rows are shown in results UI")
    performance_metrics: Optional[Dict] = Field(
        None,
        description="Workflow stage timing (audit, diagnosis, auto_heal, total)",
    )
    audit_group_id: Optional[str] = Field(
        None,
        max_length=64,
        description="Shared identifier for multi-platform audit runs",
    )

class AnalyticsPresenceAuditCreate(AnalyticsPresenceAuditBase):
    pass

class AnalyticsPresenceAuditUpdate(BaseModel):
    project_id: Optional[int] = None
    audit_session_id: Optional[str] = Field(None, max_length=255)
    url: Optional[str] = Field(None, max_length=500)
    overall_status: Optional[str] = Field(None, max_length=20)
    health_score: Optional[int] = Field(None, ge=0, le=100)
    total_scenarios: Optional[int] = Field(None, ge=0)
    passed_scenarios: Optional[int] = Field(None, ge=0)
    failed_scenarios: Optional[int] = Field(None, ge=0)
    warning_scenarios: Optional[int] = Field(None, ge=0)
    evidence_summary: Optional[Dict] = None
    recommendations: Optional[List[str]] = None
    technical_details: Optional[Dict] = None
    performance_metrics: Optional[Dict] = None

class AnalyticsPresenceAudit(AnalyticsPresenceAuditBase):
    id: int
    created_date: datetime
    scenario_results: Optional[List[AnalyticsPresenceScenario]] = None
    
    class Config:
        from_attributes = True

# Launcher detection (Adobe only) - request/response
class DetectLaunchersRequest(BaseModel):
    url: str = Field(..., max_length=500, description="URL to detect launchers on")


class DetectLaunchersResponse(BaseModel):
    adobe: bool = Field(..., description="True if Adobe Launch/DTM or Adobe Analytics detected")
    gtm: bool = Field(False, description="True if Google Tag Manager detected")
    aep: bool = Field(False, description="True if AEP Web SDK (Alloy) detected")
    error: Optional[str] = Field(None, description="Error message if detection failed")
    detection_method: str = Field("none", description="network, js, both, or none")


# Request/Response models for API endpoints
class AnalyticsPresenceAuditRequest(BaseModel):
    project_id: int = Field(..., description="Project ID to audit")
    url: str = Field(..., max_length=500, description="URL to audit")
    urls: Optional[List[str]] = Field(
        None,
        description=(
            "Optional explicit list of page URLs to audit. "
            "When provided, backend will audit these URLs (deduped/normalized) instead of crawling from `url`."
        ),
    )
    enable_proxy_rotation: bool = Field(True, description="Whether to use proxy rotation")
    max_concurrent: int = Field(3, ge=1, le=10, description="Maximum concurrent audits")
    audit_depth: str = Field("single", description="Audit depth (single, 10, 25, 50, 100, all)")
    audit_type: str = Field("launch", description="Audit type: launch (Adobe Launch/Analytics) or aep_websdk (AEP Web SDK)")
    audit_types: Optional[List[str]] = Field(
        None,
        description=(
            "Optional multi-platform selection. When provided, takes precedence over audit_type. "
            "Values: launch, gtm, aep_websdk (aliases adobe_launch, adobe, aep accepted)."
        ),
    )
    interaction_scope: Optional[List[str]] = Field(
        None,
        description="Subset of interaction_filter_key values; omit to run all interaction checks",
    )
    show_infrastructure_issues: bool = Field(
        False,
        description="When false, infrastructure/Page Load rows are hidden in results UI",
    )
    discovery_mode: str = Field(
        DEFAULT_DISCOVERY_MODE,
        description="Interaction discovery mode: off | inventory_only | prescriptive",
    )

    @field_validator("audit_types")
    @classmethod
    def _normalize_audit_types(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return value
        from services.audit_diagnosis_capabilities import normalize_audit_types

        return normalize_audit_types(value)


class PlatformAuditSlot(BaseModel):
    audit_type: str = Field(..., description="Normalized platform: launch | gtm | aep_websdk")
    audit_session_id: str = Field(..., description="Unique audit session identifier for this platform")
    audit_id: Optional[int] = Field(None, description="Database audit ID")
    status: str = Field("RUNNING", description="Audit status")
    supported_interaction_keys: Optional[List[str]] = Field(
        None,
        description="Interaction subtype keys supported for this platform",
    )


class MultiPlatformAuditResponse(BaseModel):
    audit_group_id: str = Field(..., description="Identifier tying platform runs together")
    platforms: List[PlatformAuditSlot] = Field(..., description="One slot per requested platform")
    message: str = Field("Multi-platform audit started", description="Status message")


class AuditGroupLookupResponse(BaseModel):
    audit_group_id: str = Field(..., description="Shared multi-platform audit group identifier")
    project_id: Optional[int] = Field(None, description="Project ID when all rows share one project")
    url: Optional[str] = Field(None, description="Primary audited URL")
    platforms: List[PlatformAuditSlot] = Field(
        default_factory=list,
        description="One slot per platform in the group",
    )


class AnalyticsPresenceAuditResponse(BaseModel):
    audit_session_id: str = Field(..., description="Unique audit session identifier")
    status: str = Field(..., description="Audit status (started, completed, failed)")
    message: str = Field(..., description="Status message")
    audit_id: Optional[int] = Field(None, description="Database audit ID if completed")
    task_id: Optional[str] = Field(None, description="Celery task ID for status polling")
    supported_interaction_keys: Optional[List[str]] = Field(
        None,
        description="Interaction subtype keys supported for the requested audit platform",
    )

class AnalyticsPresenceAuditSummary(BaseModel):
    total_audits: int = Field(..., description="Total number of audits performed")
    successful_audits: int = Field(..., description="Number of successful audits")
    failed_audits: int = Field(..., description="Number of failed audits")
    average_health_score: float = Field(..., description="Average health score across all audits")
    most_common_issues: List[str] = Field(..., description="Most common issues found")
    recent_audits: List[AnalyticsPresenceAudit] = Field(..., description="Recent audit results")

# Quick Analytics Scan Schemas
class QuickAnalyticsScanRequest(BaseModel):
    project_id: int = Field(..., description="Project ID")
    url: str = Field(..., max_length=500, description="Domain URL to scan")

class QuickAnalyticsScanStartResponse(BaseModel):
    scan_session_id: str = Field(..., description="Scan session ID for polling status")
    status: str = Field(..., description="Initial scan status")
    message: str = Field(..., description="Status message")

class QuickAnalyticsScanStatusResponse(BaseModel):
    scan_session_id: str = Field(..., description="Scan session ID")
    status: str = Field(..., description="Scan status: RUNNING, COMPLETED, or FAILED")
    progress_percentage: int = Field(..., ge=0, le=100, description="Progress percentage (0-100)")
    current_phase: str = Field(..., description="Current scan phase")
    current_activity: str = Field(..., description="Current activity description")
    error: Optional[str] = Field(None, description="Error message if scan failed")
    scan_duration_seconds: Optional[float] = Field(None, description="Scan duration when completed")
    results: Optional[Dict[str, Any]] = Field(None, description="Scan results if completed")

class QuickScanTimingBreakdown(BaseModel):
    browser_init_ms: Optional[float] = None
    navigation_ms: Optional[float] = None
    signal_waits_ms: Optional[float] = None
    cookies_ms: Optional[float] = None
    js_check_ms: Optional[float] = None
    detection_ms: Optional[float] = None
    cleanup_ms: Optional[float] = None

class QuickScanDurationStatsResponse(BaseModel):
    window_hours: int = Field(..., description="Lookback window in hours")
    sample_count: int = Field(..., description="Number of completed scans in window")
    avg_seconds: Optional[float] = Field(None, description="Mean scan duration")
    p50_seconds: Optional[float] = Field(None, description="Median (p50) scan duration")
    p95_seconds: Optional[float] = Field(None, description="95th percentile scan duration")
    min_seconds: Optional[float] = Field(None, description="Minimum scan duration")
    max_seconds: Optional[float] = Field(None, description="Maximum scan duration")
    slow_scans: List[Dict[str, Any]] = Field(default_factory=list, description="Recent slow scans")
    uses_duration_column: bool = Field(True, description="Whether stats used denormalized column")

class QuickAnalyticsScanResponse(BaseModel):
    success: bool = Field(..., description="Whether the scan was successful")
    url: str = Field(..., description="Scanned URL")
    adobe_beacons_detected: bool = Field(..., description="Whether Adobe Analytics beacons were detected")
    launch_container_detected: bool = Field(..., description="Whether Adobe Launch container was detected")
    rsids_found: List[str] = Field(default_factory=list, description="List of Report Suite IDs found")
    beacon_count: int = Field(..., description="Number of beacons detected")
    websdk_detected: bool = Field(False, description="Whether AEP Web SDK was detected (Launch/_satellite/window.alloy + /interact or /ee)")
    websdk_edge_requests: List[str] = Field(default_factory=list, description="Requests with /interact or /ee")
    tealium_detected: bool = Field(False, description="Whether Tealium iQ was detected (tags.tiqcdn.com and/or utag.js and/or window.utag)")
    tealium_requests: List[str] = Field(default_factory=list, description="Tealium-related request URLs (tags.tiqcdn.com / utag.js)")
    gtm_detected: bool = Field(False, description="Whether Google Tag Manager was detected")
    gtm_requests: List[str] = Field(default_factory=list, description="GTM-related request URLs")
    ga_detected: bool = Field(False, description="Whether Google Analytics 4 was detected")
    ga_requests: List[str] = Field(default_factory=list, description="GA4-related request URLs")
    scan_duration_seconds: float = Field(..., description="Scan duration in seconds")
    scan_duration_formatted: str = Field(..., description="Human-readable scan duration")
    timing_breakdown: Optional[QuickScanTimingBreakdown] = Field(None, description="Per-phase timing in milliseconds")
    js_objects: Dict[str, Any] = Field(..., description="JavaScript objects detected")
    page_blocked: bool = Field(False, description="Whether the site served a bot/security block page instead of real content")
    block_reason: Optional[str] = Field(None, description="Human-readable reason the page was judged blocked")
    block_vendor: Optional[str] = Field(None, description="Detected bot-protection vendor (Akamai, Cloudflare, ...)")
    block_status: Optional[int] = Field(None, description="HTTP status of the main document when blocked")
    error: Optional[str] = Field(None, description="Error message if scan failed")
    scan_start_time: Optional[str] = Field(None, description="Scan start timestamp")
    scan_end_time: Optional[str] = Field(None, description="Scan end timestamp")

# CTA Tracking Pydantic models
class CtaTrackingResults(BaseModel):
    """CTA tracking analysis results"""
    total_interactions: int = Field(..., description="Total number of button interactions tested")
    successful_interactions: int = Field(..., description="Number of successful interactions")
    failed_interactions: int = Field(..., description="Number of failed interactions")
    tracking_calls_with_link_params: int = Field(..., description="Number of tracking calls with link parameters")
    navigation_events: int = Field(..., description="Number of navigation events")
    popup_events: int = Field(..., description="Number of popup events")
    timeout_events: int = Field(..., description="Number of timeout events")
    success_rate: float = Field(..., description="Success rate percentage")
    link_tracking_rate: float = Field(..., description="Link tracking rate percentage")

class CtaTrackingScenario(BaseModel):
    """CTA tracking scenario result"""
    scenario_id: str = Field(..., description="Scenario identifier")
    scenario_title: str = Field(..., description="Scenario title")
    status: str = Field(..., description="Scenario status (PASS, WARN, FAIL)")
    evidence: List[str] = Field(..., description="Evidence items")
    details: str = Field(..., description="Detailed description")
    recommendation: str = Field(..., description="Recommendation for improvement")

class CtaTrackingAnalysis(BaseModel):
    """Complete CTA tracking analysis"""
    cta_tracking_results: CtaTrackingResults = Field(..., description="CTA tracking results")
    cta_scenarios: List[CtaTrackingScenario] = Field(..., description="CTA tracking scenarios")
    total_interactions: int = Field(..., description="Total interactions")
    successful_interactions: int = Field(..., description="Successful interactions")
    failed_interactions: int = Field(..., description="Failed interactions")
    tracking_calls_with_link_params: int = Field(..., description="Tracking calls with link params")
    navigation_events: int = Field(..., description="Navigation events")
    popup_events: int = Field(..., description="Popup events")
    timeout_events: int = Field(..., description="Timeout events")
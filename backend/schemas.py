from typing import List, Optional, Dict
from pydantic import BaseModel, EmailStr
from datetime import datetime

# User Pydantic models
class UserBase(BaseModel):
    name: str
    email: EmailStr
    role: str

class UserCreate(UserBase):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(UserBase):
    id: int
    created_date: datetime

    class Config:
        from_attributes = True

# Metadata models
class Platform(BaseModel):
    id: int
    name: str

class Industry(BaseModel):
    id: int
    name: str

class Environment(BaseModel):
    id: int
    name: str

class AnalyticsTool(BaseModel):
    id: int
    name: str

# Event Pydantic Models for API
class EventBase(BaseModel):
    name: str
    is_active: Optional[bool] = True

class EventCreate(EventBase):
    pass

class EventUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None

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
    project_type: Optional[str] = "general"
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    project_industry: Optional[str] = None
    project_platform: Optional[str] = None
    project_domain_url: Optional[str] = None
    project_environment: Optional[str] = None
    project_analytics_tool: Optional[str] = None

class ProjectCreate(ProjectBase):
    pass

class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    owner: Optional[str] = None
    xdr_status: Optional[int] = None
    tagxpert_status: Optional[int] = None
    project_type: Optional[str] = None
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    project_industry: Optional[str] = None
    project_platform: Optional[str] = None
    project_domain_url: Optional[str] = None
    project_environment: Optional[str] = None
    project_analytics_tool: Optional[str] = None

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

# Add these to schemas.py

# TextSpec Pydantic Models
class TextSpecBase(BaseModel):
    textspec_trigger: Optional[str] = None
    textspec_metric: Optional[str] = None
    textspec_dimention: Optional[str] = None
    is_active: Optional[bool] = True

class TextSpecCreate(TextSpecBase):
    pass

class TextSpecUpdate(BaseModel):
    textspec_trigger: Optional[str] = None
    textspec_metric: Optional[str] = None
    textspec_dimention: Optional[str] = None
    is_active: Optional[bool] = None

class TextSpec(TextSpecBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True

# TextSpec to Event mapping models
class MapTextSpecEventBase(BaseModel):
    textspec_id_bigint: int
    event_id_bigint: int
    is_active: Optional[bool] = True

class MapTextSpecEventCreate(MapTextSpecEventBase):
    pass

class MapTextSpecEventUpdate(BaseModel):
    textspec_id_bigint: Optional[int] = None
    event_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapTextSpecEvent(MapTextSpecEventBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        from_attributes = True
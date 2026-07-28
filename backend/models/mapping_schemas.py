from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime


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

class MapKpiCategoryKpiCreate(BaseModel):
    kpi_category_id_bigint: int
    kpi_id_bigint: int
    kpi_goal_id: Optional[int] = None
    is_active: bool = True

class MapKpiCategoryKpiUpdate(BaseModel):
    kpi_goal_id: Optional[int] = None
    is_active: Optional[bool] = None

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
    data_layer_path: Optional[List[str]] = None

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


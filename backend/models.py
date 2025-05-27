from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime
from typing import Optional, List
import warnings

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# User model
class UserDB(SQLModel, table=True):
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(max_length=255)
    email: str = Field(max_length=255, unique=True, index=True)
    role: str = Field(max_length=50)
    hashed_password: str = Field(max_length=255)
    created_date: datetime = Field(default_factory=datetime.utcnow)

class KpiCategoryRequest(SQLModel):
    kpi_category_ids: List[int] = Field(..., description="List of KPI category IDs")
    kpi_goal_id: Optional[List[int]] = Field(default=None, description="Optional list of KPI goal IDs")
    is_active: Optional[bool] = Field(default=None, description="Optional filter for active status")

# Project model
class ProjectDB(SQLModel, table=True):
    __tablename__ = "projects"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    title: Optional[str] = Field(default=None, max_length=255)
    owner: Optional[str] = Field(default="Ganesh", max_length=100)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    xdr_status: int = Field(default=50)
    tagxpert_status: int = Field(default=50)
    project_type: Optional[str] = Field(default=None, max_length=50)
    project_name: Optional[str] = Field(default=None, max_length=255)
    project_description: Optional[str] = Field(default=None, max_length=1000)
    project_industry: Optional[str] = Field(default=None, max_length=100)
    project_platform: Optional[str] = Field(default=None, max_length=100)
    project_domain_url: Optional[str] = Field(default=None, max_length=255)
    project_environment: Optional[str] = Field(default=None, max_length=50)
    project_analytics_tool: Optional[str] = Field(default=None, max_length=100)
    
    # Relationships
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="project")

# Goal model
class GoalDB(SQLModel, table=True):
    __tablename__ = "goals"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    goal_kpi_mappings: List["MapGoalKpiDB"] = Relationship(back_populates="goal")
    goal_kpi_category_mappings: List["MapGoalKpiCategoryDB"] = Relationship(back_populates="goal")
    goal_kpi_category_kpi_mappings: List["MapGoalKpiCategoryKpiDB"] = Relationship(back_populates="goal")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="goal")
    kpi_category_kpi_goal_mappings: List["MapKpiCategoryKpiDB"] = Relationship(back_populates="goal")

# KPI Category model
class KpiCategoryDB(SQLModel, table=True):
    __tablename__ = "kpi_categories"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    goal_kpi_category_mappings: List["MapGoalKpiCategoryDB"] = Relationship(back_populates="kpi_category")
    kpi_category_kpi_mappings: List["MapKpiCategoryKpiDB"] = Relationship(back_populates="kpi_category")
    goal_kpi_category_kpi_mappings: List["MapGoalKpiCategoryKpiDB"] = Relationship(back_populates="kpi_category")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="kpi_category")

# KPI model
class KpiDB(SQLModel, table=True):
    __tablename__ = "kpis"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    goal_kpi_mappings: List["MapGoalKpiDB"] = Relationship(back_populates="kpi")
    kpi_category_kpi_mappings: List["MapKpiCategoryKpiDB"] = Relationship(back_populates="kpi")
    kpi_metric_mappings: List["MapKpiMetricDB"] = Relationship(back_populates="kpi")
    kpi_dimension_mappings: List["MapKpiDimensionDB"] = Relationship(back_populates="kpi")
    goal_kpi_category_kpi_mappings: List["MapGoalKpiCategoryKpiDB"] = Relationship(back_populates="kpi")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="kpi")

# Type model
class TypeDB(SQLModel, table=True):
    __tablename__ = "types"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)

# Metric model
class MetricDB(SQLModel, table=True):
    __tablename__ = "metrics"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    kpi_metric_mappings: List["MapKpiMetricDB"] = Relationship(back_populates="metric")
    metric_event_mappings: List["MapMetricEventDB"] = Relationship(back_populates="metric")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="metric")

# Dimension model
class DimensionDB(SQLModel, table=True):
    __tablename__ = "dimensions"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    kpi_dimension_mappings: List["MapKpiDimensionDB"] = Relationship(back_populates="dimension")
    dimension_evar_mappings: List["MapDimensionEvarDB"] = Relationship(back_populates="dimension")
    dimension_property_mappings: List["MapDimensionPropertyDB"] = Relationship(back_populates="dimension")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="dimension")

# EVar model
class EvarDB(SQLModel, table=True):
    __tablename__ = "evars"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    Context: Optional[str] = Field(default=None, max_length=255)
    Adobe_Analytics_Name: Optional[str] = Field(default=None, max_length=255)
    Status: Optional[str] = Field(default=None, max_length=50)  # ENUM('Enabled', 'Disabled')
    Expiration: Optional[str] = Field(default=None, max_length=255)
    Platforms: Optional[str] = Field(default=None, max_length=50)  # ENUM('Web', 'App')
    Description: Optional[str] = Field(default=None, max_length=1000)
    WhereWhenToSet: Optional[str] = Field(default=None, max_length=1000)
    SetExample: Optional[str] = Field(default=None, max_length=1000)
    KeyNotes: Optional[str] = Field(default=None, max_length=1000)
    allocation: Optional[str] = Field(default=None, max_length=255)
    type: Optional[str] = Field(default=None, max_length=255)
    
    # Relationships
    dimension_evar_mappings: List["MapDimensionEvarDB"] = Relationship(back_populates="evar")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="evar")

# Property model
class PropertyDB(SQLModel, table=True):
    __tablename__ = "properties"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    Context: Optional[str] = Field(default=None, max_length=255)
    Adobe_Analytics_Name: Optional[str] = Field(default=None, max_length=255)
    Status: Optional[str] = Field(default=None, max_length=50)  # ENUM('Enabled', 'Disabled')
    Platforms: Optional[str] = Field(default=None, max_length=50)  # ENUM('Web', 'App')
    Description: Optional[str] = Field(default=None, max_length=1000)
    WhereWhenToSet: Optional[str] = Field(default=None, max_length=1000)
    SetExample: Optional[str] = Field(default=None, max_length=1000)
    KeyNotes: Optional[str] = Field(default=None, max_length=1000)
    ReportsAndAnalytics: Optional[str] = Field(default=None, max_length=1000)
    Path: Optional[str] = Field(default=None, max_length=50)
    
    # Relationships
    dimension_property_mappings: List["MapDimensionPropertyDB"] = Relationship(back_populates="property")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="property")

# Event model
class EventDB(SQLModel, table=True):
    __tablename__ = "events"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = Field(default=True)
    Context: Optional[str] = Field(default=None, max_length=255)
    Adobe_Analytics_Name: Optional[str] = Field(default=None, max_length=255)
    Status: Optional[str] = Field(default=None, max_length=50)  # ENUM('Enabled', 'Disabled')
    Platforms: Optional[str] = Field(default=None, max_length=50)  # ENUM('Web', 'App')
    Description: Optional[str] = Field(default=None, max_length=1000)
    WhereWhenToSet: Optional[str] = Field(default=None, max_length=1000)
    SetExample: Optional[str] = Field(default=None, max_length=1000)
    KeyNotes: Optional[str] = Field(default=None, max_length=1000)
    Type: Optional[str] = Field(default=None, max_length=255)
    visibility: Optional[str] = Field(default=None, max_length=255)
    tech_spec_trigger: Optional[str] = Field(default=None, max_length=255)
    tech_spec_metric: Optional[str] = Field(default=None, max_length=255)
    tech_spec_dimension: Optional[str] = Field(default=None, max_length=255)
    datalayer_trigger: Optional[str] = Field(default=None, max_length=255)
    datalayer_event_name: Optional[str] = Field(default=None, max_length=255)
    datalayer_path: Optional[str] = Field(default=None, max_length=255)
    unique_event_recording: Optional[str] = Field(default=None, max_length=255)
    
    # Relationships
    metric_event_mappings: List["MapMetricEventDB"] = Relationship(back_populates="event")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="event")
    textspec_event_mappings: List["MapTextSpecEventDB"] = Relationship(back_populates="event")

# Mapping Tables with Foreign Keys

# Goal-KPI mapping
class MapGoalKpiDB(SQLModel, table=True):
    __tablename__ = "map_goal_kpi"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", index=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    goal: "GoalDB" = Relationship(back_populates="goal_kpi_mappings")
    kpi: "KpiDB" = Relationship(back_populates="goal_kpi_mappings")

# Goal-KPI Category mapping
class MapGoalKpiCategoryDB(SQLModel, table=True):
    __tablename__ = "map_goal_kpi_category"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", index=True)
    kpi_category_id_bigint: int = Field(foreign_key="kpi_categories.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    goal: "GoalDB" = Relationship(back_populates="goal_kpi_category_mappings")
    kpi_category: "KpiCategoryDB" = Relationship(back_populates="goal_kpi_category_mappings")

# KPI Category-KPI mapping
class MapKpiCategoryKpiDB(SQLModel, table=True):
    __tablename__ = "map_kpi_category_kpi"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    kpi_category_id_bigint: int = Field(foreign_key="kpi_categories.id", index=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    kpi_goal_id: int = Field(foreign_key="goals.id")
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    kpi_category: "KpiCategoryDB" = Relationship(back_populates="kpi_category_kpi_mappings")
    kpi: "KpiDB" = Relationship(back_populates="kpi_category_kpi_mappings")
    goal: "GoalDB" = Relationship(back_populates="kpi_category_kpi_goal_mappings")

# KPI-Metric mapping
class MapKpiMetricDB(SQLModel, table=True):
    __tablename__ = "map_kpi_metric"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    metric_id_bigint: int = Field(foreign_key="metrics.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    kpi: "KpiDB" = Relationship(back_populates="kpi_metric_mappings")
    metric: "MetricDB" = Relationship(back_populates="kpi_metric_mappings")

# KPI-Dimension mapping
class MapKpiDimensionDB(SQLModel, table=True):
    __tablename__ = "map_kpi_dimension"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    dimension_id_bigint: int = Field(foreign_key="dimensions.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    kpi: "KpiDB" = Relationship(back_populates="kpi_dimension_mappings")
    dimension: "DimensionDB" = Relationship(back_populates="kpi_dimension_mappings")

# Metric-Event mapping
class MapMetricEventDB(SQLModel, table=True):
    __tablename__ = "map_metric_event"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    metric_id_bigint: int = Field(foreign_key="metrics.id", index=True)
    event_id_bigint: int = Field(foreign_key="events.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    metric: "MetricDB" = Relationship(back_populates="metric_event_mappings")
    event: "EventDB" = Relationship(back_populates="metric_event_mappings")

# Dimension-EVar mapping
class MapDimensionEvarDB(SQLModel, table=True):
    __tablename__ = "map_dimension_evar"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    dimension_id_bigint: int = Field(foreign_key="dimensions.id", index=True)
    evar_id_bigint: int = Field(foreign_key="evars.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    dimension: "DimensionDB" = Relationship(back_populates="dimension_evar_mappings")
    evar: "EvarDB" = Relationship(back_populates="dimension_evar_mappings")

# Dimension-Property mapping
class MapDimensionPropertyDB(SQLModel, table=True):
    __tablename__ = "map_dimension_property"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    dimension_id_bigint: int = Field(foreign_key="dimensions.id", index=True)
    property_id_bigint: int = Field(foreign_key="properties.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    dimension: "DimensionDB" = Relationship(back_populates="dimension_property_mappings")
    property: "PropertyDB" = Relationship(back_populates="dimension_property_mappings")

# Goal-KPI Category-KPI mapping (three-way mapping)
class MapGoalKpiCategoryKpiDB(SQLModel, table=True):
    __tablename__ = "map_goal_kpi_category_kpi"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", index=True)
    kpi_category_id_bigint: int = Field(foreign_key="kpi_categories.id", index=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    updated_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    goal: "GoalDB" = Relationship(back_populates="goal_kpi_category_kpi_mappings")
    kpi_category: "KpiCategoryDB" = Relationship(back_populates="goal_kpi_category_kpi_mappings")
    kpi: "KpiDB" = Relationship(back_populates="goal_kpi_category_kpi_mappings")

# KPI Structured Details with all relationships
class KpiStructuredDetailsDB(SQLModel, table=True):
    __tablename__ = "kpi_structured_details"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    
    # KPI details with foreign key
    kpi_id: int = Field(foreign_key="kpis.id", index=True)
    kpi_name: str = Field(max_length=255)
    is_kpi_active: bool = Field(default=True)
    
    # Project details with foreign key
    project_id: int = Field(foreign_key="projects.id", index=True)
    project_title: Optional[str] = Field(default=None, max_length=255)
    project_owner: Optional[str] = Field(default=None, max_length=100)
    project_type: Optional[str] = Field(default=None, max_length=50)
    project_industry: Optional[str] = Field(default=None, max_length=100)
    project_platform: Optional[str] = Field(default=None, max_length=100)
    project_environment: Optional[str] = Field(default=None, max_length=50)
    project_analytics_tool: Optional[str] = Field(default=None, max_length=100)
    
    # KPI Category mapping with foreign key
    kpi_category_id: Optional[int] = Field(default=None, foreign_key="kpi_categories.id")
    kpi_category_name: Optional[str] = Field(default=None, max_length=255)
    
    # Goal mapping with foreign key
    goal_id: Optional[int] = Field(default=None, foreign_key="goals.id")
    goal_name: Optional[str] = Field(default=None, max_length=255)
    
    # Metric details with foreign key
    metric_id: int = Field(foreign_key="metrics.id", index=True)
    metric_name: str = Field(max_length=255)
    is_metric_active: bool = Field(default=True)
    events_count: int = Field(default=0)
    
    # Dimension details with foreign key
    dimension_id: int = Field(foreign_key="dimensions.id", index=True)
    dimension_name: str = Field(max_length=255)
    is_dimension_active: bool = Field(default=True)
    evars_count: int = Field(default=0)
    properties_count: int = Field(default=0)
    
    # Event details with foreign key
    event_id: Optional[int] = Field(default=None, foreign_key="events.id")
    event_name: Optional[str] = Field(default=None, max_length=255)
    event_type: Optional[str] = Field(default=None, max_length=100)
    event_visibility: Optional[str] = Field(default=None, max_length=255)
    event_tech_spec_trigger: Optional[str] = Field(default=None, max_length=255)
    event_tech_spec_metric: Optional[str] = Field(default=None, max_length=255)
    event_tech_spec_dimension: Optional[str] = Field(default=None, max_length=255)
    event_datalayer_trigger: Optional[str] = Field(default=None, max_length=255)
    event_datalayer_event_name: Optional[str] = Field(default=None, max_length=255)
    event_datalayer_path: Optional[str] = Field(default=None, max_length=255)
    event_unique_event_recording: Optional[str] = Field(default=None, max_length=255)
    
    # eVar details with foreign key
    evar_id: Optional[int] = Field(default=None, foreign_key="evars.id")
    evar_name: Optional[str] = Field(default=None, max_length=255)
    evar_allocation: Optional[str] = Field(default=None, max_length=255)
    evar_type: Optional[str] = Field(default=None, max_length=255)
    
    # Property details with foreign key
    property_id: Optional[int] = Field(default=None, foreign_key="properties.id")
    property_name: Optional[str] = Field(default=None, max_length=255)
    
    created_date: datetime = Field(default_factory=datetime.utcnow)
    updated_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    kpi: "KpiDB" = Relationship(back_populates="kpi_structured_details")
    project: "ProjectDB" = Relationship(back_populates="kpi_structured_details")
    kpi_category: Optional["KpiCategoryDB"] = Relationship(back_populates="kpi_structured_details")
    goal: Optional["GoalDB"] = Relationship(back_populates="kpi_structured_details")
    metric: "MetricDB" = Relationship(back_populates="kpi_structured_details")
    dimension: "DimensionDB" = Relationship(back_populates="kpi_structured_details")
    event: Optional["EventDB"] = Relationship(back_populates="kpi_structured_details")
    evar: Optional["EvarDB"] = Relationship(back_populates="kpi_structured_details")
    property: Optional["PropertyDB"] = Relationship(back_populates="kpi_structured_details")

    # Add this to models.py

# TextSpec model
class TextSpecDB(SQLModel, table=True):
    __tablename__ = "textspec"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    textspec_trigger: Optional[str] = Field(default=None, max_length=255)
    textspec_metric: Optional[str] = Field(default=None, max_length=255)
    textspec_dimention: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    textspec_event_mappings: List["MapTextSpecEventDB"] = Relationship(back_populates="textspec")

# Update EventDB model - add this relationship
# Add this line to the EventDB class relationships section:
textspec_event_mappings: List["MapTextSpecEventDB"] = Relationship(back_populates="event")

# TextSpec-Event mapping
class MapTextSpecEventDB(SQLModel, table=True):
    __tablename__ = "map_textspec_event"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    textspec_id_bigint: int = Field(foreign_key="textspec.id", index=True)
    event_id_bigint: int = Field(foreign_key="events.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    textspec: "TextSpecDB" = Relationship(back_populates="textspec_event_mappings")
    event: "EventDB" = Relationship(back_populates="textspec_event_mappings")
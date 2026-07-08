from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz
import warnings

# Suppress bcrypt warnings
warnings.filterwarnings("ignore", message="error reading bcrypt version")

# Helper function for timezone-aware datetime
def utc_now():
    """Return current UTC time with timezone awareness"""
    return datetime.now(timezone.utc)

# User model
class UserDB(SQLModel, table=True):
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: Optional[str] = Field(max_length=255)
    email: str = Field(max_length=255, unique=True, index=True)
    role: str = Field(max_length=50)
    allowed_domain: Optional[str] = Field(default=None, max_length=255, index=True)
    hashed_password: str = Field(max_length=255)
    created_date: datetime = Field(default_factory=utc_now)
    is_active: bool = Field(default=True)
    
    def __str__(self):
        return self.name or f"User {self.id}"


class SignupRequestDB(SQLModel, table=True):
    __tablename__ = "signup_requests"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255)
    domain_name: str = Field(max_length=255)
    mobile_number: str = Field(max_length=20, index=True)
    email: str = Field(max_length=255, index=True)
    status: str = Field(default="pending", max_length=20, index=True)  # pending | approved | rejected
    submitted_at: datetime = Field(default_factory=utc_now, index=True)
    approved_at: Optional[datetime] = Field(default=None)
    approved_by: Optional[str] = Field(default=None, max_length=255)
    created_user_id: Optional[int] = Field(default=None, foreign_key="users.id")

class ActivityLogDB(SQLModel, table=True):
    """
    Global activity log for user/admin actions (Settings + Projects, etc.).
    Kept intentionally small and JSON-backed for flexible details payloads.
    """

    __tablename__ = "activity_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, index=True)

    actor_user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    actor_email: Optional[str] = Field(default=None, max_length=255, index=True)

    category: str = Field(max_length=50, index=True)  # auth | user | project | audit | deploy | validate | integration
    action: str = Field(max_length=80, index=True)  # stable action code (e.g., AUTH_LOGIN, PROJECT_CREATE)
    description: str = Field(max_length=500, index=True)

    details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))


class IntegrationSettingDB(SQLModel, table=True):
    """
    Key-value style integration settings persisted from Settings UI.
    Currently used for the Web Proxy enable/disable toggle.
    """

    __tablename__ = "integration_settings"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=100, unique=True, index=True)
    is_enabled: bool = Field(default=False)
    proxy_entries: Optional[str] = Field(default=None, sa_column=Column(Text))
    # Generic per-integration settings payload (JSON). Used for non-proxy settings.
    settings_json: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utc_now, index=True)
    updated_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    updated_by_email: Optional[str] = Field(default=None, max_length=255)

class Industry(SQLModel, table=True):
    """Industry table with minimal fields."""
    
    __tablename__ = "industries"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=100, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    industry_goals: List["MapGoalIndustryDB"] = Relationship(back_populates="industry")
    projects: List["ProjectDB"] = Relationship(back_populates="industry")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<Industry(id={self.id}, name='{self.name}', active={self.is_active})>"

    def __str__(self):
        return self.name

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
class GoalDB(SQLModel, table=True):
    __tablename__ = "goals"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    goal_kpi_mappings: List["MapGoalKpiDB"] = Relationship(back_populates="goal")
    goal_kpi_category_mappings: List["MapGoalKpiCategoryDB"] = Relationship(back_populates="goal")
    goal_kpi_category_kpi_mappings: List["MapGoalKpiCategoryKpiDB"] = Relationship(back_populates="goal")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="goal")
    kpi_category_kpi_goal_mappings: List["MapKpiCategoryKpiDB"] = Relationship(back_populates="goal")
    goal_industries: List["MapGoalIndustryDB"] = Relationship(back_populates="goal")

    def __str__(self):
        return self.name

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

    def __str__(self):
        return self.name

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

    def __str__(self):
        return self.name

# Type model
class TypeDB(SQLModel, table=True):
    __tablename__ = "types"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)

    def __str__(self):
        return self.name

# Metric model
class MetricDB(SQLModel, table=True):
    __tablename__ = "metrics"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    kpi_metric_mappings: List["MapKpiMetricDB"] = Relationship(back_populates="metric")
    metric_event_mappings: List["MapMetricEventDB"] = Relationship(back_populates="metric")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="metric")

    def __str__(self):
        return self.name

# Dimension model
class DimensionDB(SQLModel, table=True):
    __tablename__ = "dimensions"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
    is_active: bool = Field(default=True)
    
    # Relationships
    kpi_dimension_mappings: List["MapKpiDimensionDB"] = Relationship(back_populates="dimension")
    dimension_evar_mappings: List["MapDimensionEvarDB"] = Relationship(back_populates="dimension")
    dimension_property_mappings: List["MapDimensionPropertyDB"] = Relationship(back_populates="dimension")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="dimension")

    def __str__(self):
        return self.name

# EVar model
class EvarDB(SQLModel, table=True):
    __tablename__ = "evars"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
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
    datalayer_path: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    
    # Relationships
    dimension_evar_mappings: List["MapDimensionEvarDB"] = Relationship(back_populates="evar")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="evar")

    def __str__(self):
        return self.name

# Property model
class PropertyDB(SQLModel, table=True):
    __tablename__ = "properties"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(max_length=255, unique=True, index=True)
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

    def __str__(self):
        return self.name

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
    # Optional Adobe Experience Platform / Web SDK XDM field path for this event (UI + docs).
    aep_xdm_path: Optional[str] = Field(default=None, max_length=512)
    datalayer_path: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    unique_event_recording: Optional[str] = Field(default=None, max_length=255)
    event_scope: Optional[str] = Field(default=None, max_length=255)
    event_trigger_type: Optional[str] = Field(default=None, max_length=255)
    
    # Relationships
    metric_event_mappings: List["MapMetricEventDB"] = Relationship(back_populates="event")
    kpi_structured_details: List["KpiStructuredDetailsDB"] = Relationship(back_populates="event")

    def __str__(self):
        return self.name

# Mapping Tables with Foreign Keys

# Goal-KPI mapping
class MapGoalKpiDB(SQLModel, table=True):
    __tablename__ = "map_goal_kpi"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", index=True)
    kpi_id_bigint: int = Field(foreign_key="kpis.id", index=True)
    is_active: bool = Field(default=True)
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    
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
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: datetime = Field(default_factory=utc_now)
    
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
    event_datalayer_path: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    event_unique_event_recording: Optional[str] = Field(default=None, max_length=255)
    event_scope: Optional[str] = Field(default=None, max_length=255)
    event_trigger_type: Optional[str] = Field(default=None, max_length=255)
    
    # eVar details with foreign key
    evar_id: Optional[int] = Field(default=None, foreign_key="evars.id")
    evar_name: Optional[str] = Field(default=None, max_length=255)
    evar_allocation: Optional[str] = Field(default=None, max_length=255)
    evar_type: Optional[str] = Field(default=None, max_length=255)
    evar_datalayer_path: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    
    # Property details with foreign key
    property_id: Optional[int] = Field(default=None, foreign_key="properties.id")
    property_name: Optional[str] = Field(default=None, max_length=255)
    
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: datetime = Field(default_factory=utc_now)
    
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

# Project Complete details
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
    
class MapGoalIndustryDB(SQLModel, table=True):
    """Mapping table between Goals and Industries."""
    
    __tablename__ = "map_goal_industry"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    goal_id_bigint: int = Field(foreign_key="goals.id", description="Foreign key to goals table")
    industry_id_bigint: int = Field(foreign_key="industries.id", description="Foreign key to industries table")
    is_active: bool = Field(default=True, description="Whether this mapping is active")
    created_date: datetime = Field(
        default_factory=lambda: datetime.now(pytz.UTC),
        description="When this mapping was created"
    )
    
    goal: Optional["GoalDB"] = Relationship(back_populates="goal_industries")
    industry: Optional["Industry"] = Relationship(back_populates="industry_goals")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<MapGoalIndustryDB(id={self.id}, goal_id={self.goal_id_bigint}, industry_id={self.industry_id_bigint}, active={self.is_active})>"


# AutoTag Configuration Model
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
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    auto_tag_schema_details: Optional[str] = Field(default=None)  # JSON string
    auto_tag_project_details: Optional[str] = Field(default=None)  # JSON string
    auto_tag_status: str = Field(default="pending")  # pending, running, completed, failed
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


class DeployRequestDB(SQLModel, table=True):
    """
    Deploy request queue (WBS 3.1).

    A deploy is submitted as a request (status=pending) and a reviewer/approver
    moves it to approved / rejected (or the submitter cancels it). The state
    machine lives in services/deploy_request_queue.py.

    NOTE: this table ALREADY EXISTS in the production DB with live rows; the
    column names here match that schema exactly (deployment_type, requested_by_*,
    reviewed_by_*, review_comment) so the model maps onto the real table. The
    existing FK ``config_id -> autotag_configure.id`` is what drives
    ``_purge_deploy_requests_for_project`` (base_routes) on project delete.
    """

    __tablename__ = "deploy_requests"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    config_id: int = Field(foreign_key="autotag_configure.id", index=True)  # NOT NULL in DB
    deployment_type: str = Field(default="adobe", max_length=20)  # adobe | gtm

    status: str = Field(default="pending", max_length=20, index=True)  # pending | approved | rejected | cancelled

    requested_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    requested_by_email: Optional[str] = Field(default=None, max_length=255, index=True)
    requested_by_role: Optional[str] = Field(default=None, max_length=50)  # requester's role at submit time

    reviewed_by_user_id: Optional[int] = Field(default=None, foreign_key="users.id")
    reviewed_by_email: Optional[str] = Field(default=None, max_length=255)
    review_comment: Optional[str] = Field(default=None, max_length=1000)  # reviewer's note; DB is varchar(1000)

    implementation_id: Optional[str] = Field(default=None, index=True)  # set when an approved deploy runs

    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)

    def __repr__(self) -> str:
        return f"<DeployRequestDB(id={self.id}, project_id={self.project_id}, status={self.status})>"

    def __str__(self):
        return f"DeployRequest {self.id} for Project {self.project_id} ({self.status})"


class DeployRequestRecheckDB(SQLModel, table=True):
    """
    Post-deploy re-check linked to a deploy request (WBS 3.3).

    A re-check runs the existing credential-free analytics scan against the
    project's deployed URL and records whether the expected tag/Web SDK signal
    is present. NEW table (absent in prod as of 2026-06-24, verified read-only);
    created by create_all, touches no existing table. Linked to the deploy
    request via ``deploy_request_id`` (+ the 3.1 ``implementation_id`` hook).
    """

    __tablename__ = "deploy_request_rechecks"

    id: Optional[int] = Field(default=None, primary_key=True)
    deploy_request_id: int = Field(foreign_key="deploy_requests.id", index=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    implementation_id: Optional[str] = Field(default=None, index=True)  # copied from the request (3.1 hook)
    deployment_type: str = Field(default="adobe", max_length=20)  # adobe | gtm
    url: Optional[str] = Field(default=None, max_length=512)  # audited URL (project.project_domain_url)

    status: str = Field(default="pending", max_length=20, index=True)  # pending|running|passed|failed|error
    expected_signal: Optional[str] = Field(default=None, max_length=50)  # adobe | gtm
    detected: Optional[Dict] = Field(default=None, sa_column=Column(JSON))  # detection flags from the scan
    summary: Optional[str] = Field(default=None, max_length=1000)
    scan_session_id: Optional[str] = Field(default=None, max_length=100)

    created_at: datetime = Field(default_factory=utc_now, index=True)
    completed_at: Optional[datetime] = Field(default=None)

    def __repr__(self) -> str:
        return f"<DeployRequestRecheckDB(id={self.id}, deploy_request_id={self.deploy_request_id}, status={self.status})>"

    def __str__(self):
        return f"DeployRecheck {self.id} for request {self.deploy_request_id} ({self.status})"


# Audit model
class AuditDB(SQLModel, table=True):
    """Audit table for tracking project audits"""
    __tablename__ = "audits"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    project_name: Optional[str] = Field(default=None, max_length=255)
    analytics_tool: Optional[str] = Field(default=None, max_length=100)
    platform: Optional[str] = Field(default=None, max_length=100)
    audit_date: Optional[datetime] = Field(default=None)
    tag_health: Optional[str] = Field(default=None, max_length=50)  # e.g., "Good", "Poor", "Critical"
    status: Optional[str] = Field(default="pending", max_length=50)  # e.g., "pending", "completed", "failed"
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: Optional[datetime] = Field(default=None)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audits")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AuditDB(id={self.id}, project_id={self.project_id}, status={self.status})>"
    
    def __str__(self):
        return f"Audit {self.id} for Project {self.project_id}"

class AuditScheduleDB(SQLModel, table=True):
    """Audit controller schedule table for one-time and recurring runs."""
    __tablename__ = "audit_schedules"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    target_url: str = Field(max_length=500)
    target_urls_json: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    audit_type: str = Field(default="launch", max_length=50)
    audit_depth: str = Field(default="single", max_length=50)

    # once | interval_days
    schedule_type: str = Field(default="once", max_length=20)
    run_at: Optional[datetime] = Field(default=None, index=True)
    interval_days: Optional[int] = Field(default=None)
    next_run_at: Optional[datetime] = Field(default=None, index=True)
    last_run_at: Optional[datetime] = Field(default=None)
    last_status: Optional[str] = Field(default=None, max_length=50)
    interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    is_active: bool = Field(default=True, index=True)
    created_date: datetime = Field(default_factory=utc_now, index=True)
    updated_date: Optional[datetime] = Field(default=None)

    def __repr__(self) -> str:
        return f"<AuditScheduleDB(id={self.id}, project_id={self.project_id}, type={self.schedule_type}, active={self.is_active})>"

# AuditLog model
class AuditLogDB(SQLModel, table=True):
    """AuditLog table for storing detailed audit analysis results"""
    __tablename__ = "audit_logs"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    project_name: Optional[str] = Field(default=None, max_length=255)
    tag_detected: Optional[str] = Field(default=None, max_length=1000)  # Comma-separated tags or JSON
    issues_found: Optional[str] = Field(default=None, max_length=1000)  # Comma-separated issues or JSON
    score: Optional[float] = Field(default=None)  # Audit score (0-100)
    full_analysis: Optional[Dict] = Field(default=None, sa_column=Column(JSON))  # Full analysis in JSON format
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: Optional[datetime] = Field(default=None)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audit_logs")

class AuditSessionLogDB(SQLModel, table=True):
    """Real-time audit session logs for live monitoring"""
    __tablename__ = "audit_session_logs"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    audit_session_id: str = Field(max_length=255, index=True)
    project_id: Optional[int] = Field(foreign_key="projects.id", index=True)
    level: str = Field(max_length=20)  # INFO, WARN, ERROR, SUCCESS
    message: str = Field(max_length=1000)
    url: Optional[str] = Field(max_length=500, default=None)
    # Optional structured payload for richer UI logs (stored as JSON in DB)
    data: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationship
    project: Optional["ProjectDB"] = Relationship(back_populates="audit_session_logs")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AuditLogDB(id={self.id}, project_id={self.project_id}, score={self.score})>"
    
    def __str__(self):
        return f"AuditLog {self.id} for Project {self.project_id}"

# Analytics Presence Audit Models
class AnalyticsPresenceAuditDB(SQLModel, table=True):
    """Analytics Presence Audit table for storing comprehensive analytics audit results"""
    __tablename__ = "analytics_presence_audits"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    url: str = Field(max_length=500)
    overall_status: str = Field(max_length=20)  # PASS, WARN, FAIL, UNKNOWN
    health_score: int = Field(default=0)  # 0-100
    total_scenarios: int = Field(default=0)
    passed_scenarios: int = Field(default=0)
    failed_scenarios: int = Field(default=0)
    warning_scenarios: int = Field(default=0)
    evidence_summary: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    recommendations: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    technical_details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    show_infrastructure_issues: bool = Field(default=False)
    performance_metrics: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    audit_group_id: Optional[str] = Field(default=None, max_length=64, index=True)
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationships
    project: Optional["ProjectDB"] = Relationship(back_populates="analytics_presence_audits")
    scenario_results: List["AnalyticsPresenceScenarioDB"] = Relationship(back_populates="audit")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AnalyticsPresenceAuditDB(id={self.id}, project_id={self.project_id}, status={self.overall_status})>"
    
    def __str__(self):
        return f"AnalyticsPresenceAudit {self.id} - {self.url}"

class AnalyticsPresenceScenarioDB(SQLModel, table=True):
    """Analytics Presence Scenario table for storing individual scenario results"""
    __tablename__ = "analytics_presence_scenarios"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(foreign_key="analytics_presence_audits.id", index=True)
    scenario_id: str = Field(max_length=100)  # scenario_1, scenario_2, etc.
    scenario_title: str = Field(max_length=255)
    status: str = Field(max_length=20)  # PASS, WARN, FAIL, INFO, UNKNOWN
    evidence: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    details: Optional[str] = Field(default=None, max_length=1000)
    recommendation: Optional[str] = Field(default=None, max_length=1000)
    source_url: Optional[str] = Field(default=None, max_length=500)
    interaction_filter_key: Optional[str] = Field(default=None, max_length=32, index=True)
    category: Optional[str] = Field(default=None, max_length=128)
    ui_details: Optional[str] = Field(default=None, sa_column=Column(Text))
    element_metadata: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationships
    audit: Optional["AnalyticsPresenceAuditDB"] = Relationship(back_populates="scenario_results")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AnalyticsPresenceScenarioDB(id={self.id}, scenario_id={self.scenario_id}, status={self.status})>"
    
    def __str__(self):
        return f"Scenario {self.scenario_id} - {self.status}"


class HealInteractionMappingDB(SQLModel, table=True):
    """
    Configurable heal interaction mappings (instance-agnostic).

    mapping_kind values:
      - interaction_trigger: source_key=interaction, canonical_trigger=token
      - issue_type_to_interaction: source_key=issue_type, target_key=interaction
      - form_phase_trigger: source_key=phase_key, canonical_trigger=token
      - path_root_to_interaction: source_key=path_root, target_key=interaction
      - scenario_issue_type: source_key=scenario_id, target_key=issue_type
      - infrastructure_scenario: source_key=scenario_id
      - interaction_requires_rules: source_key=interaction
      - interaction_requires_data_layer: source_key=interaction
    """

    __tablename__ = "heal_interaction_mappings"
    __table_args__ = (
        UniqueConstraint(
            "mapping_kind",
            "source_key",
            "target_key",
            "canonical_trigger",
            name="uq_heal_interaction_mapping",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    mapping_kind: str = Field(max_length=64, index=True)
    source_key: str = Field(max_length=128, index=True)
    target_key: Optional[str] = Field(default=None, max_length=128)
    canonical_trigger: Optional[str] = Field(default=None, max_length=64)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True


class AuditInteractionFilterKeyDB(SQLModel, table=True):
    """Master registry of interaction filter keys with category taxonomy grouping."""

    __tablename__ = "audit_interaction_filter_keys"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(max_length=32, unique=True, index=True)
    label: str = Field(max_length=128)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    engine_gate: Optional[str] = Field(default=None, max_length=64)
    taxonomy_category_key: Optional[str] = Field(default=None, max_length=64, index=True)
    taxonomy_category_label: Optional[str] = Field(default=None, max_length=128)
    taxonomy_category_sort_order: int = Field(default=0)
    execution_profile: Optional[str] = Field(default=None, max_length=16)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Config:
        from_attributes = True


class AuditInteractionFilterMappingDB(SQLModel, table=True):
    """Resolver mappings from engine facts to interaction filter keys."""

    __tablename__ = "audit_interaction_filter_mappings"
    __table_args__ = (
        UniqueConstraint(
            "mapping_kind",
            "source_key",
            "target_key",
            "canonical_trigger",
            name="uq_audit_interaction_filter_mapping",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    mapping_kind: str = Field(max_length=64, index=True)
    source_key: str = Field(max_length=128, index=True)
    target_key: Optional[str] = Field(default=None, max_length=32)
    canonical_trigger: Optional[str] = Field(default=None, max_length=64)
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True


class TrackingBlueprintDB(SQLModel, table=True):
    """
    Prescriptive tracking contract templates per interaction subtype and platform.

    Maps interaction_filter_key + platform → event, datalayer root, fields, heal metadata.
    """

    __tablename__ = "tracking_blueprint_registry"
    __table_args__ = (
        UniqueConstraint(
            "interaction_filter_key",
            "platform",
            name="uq_tracking_blueprint_key_platform",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    interaction_filter_key: str = Field(max_length=32, index=True)
    platform: str = Field(max_length=32, index=True)
    label: str = Field(max_length=128)
    coarse_interaction: str = Field(max_length=32)
    datalayer_event_name: str = Field(max_length=128)
    datalayer_root: str = Field(max_length=64)
    event_trigger_type: str = Field(max_length=32)
    beacon_type: Optional[str] = Field(default=None, max_length=16)
    required_fields: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    optional_fields: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    field_bindings: Dict[str, str] = Field(default_factory=dict, sa_column=Column(JSON))
    dimension_mappings: List[Dict] = Field(default_factory=list, sa_column=Column(JSON))
    scenario_id: Optional[str] = Field(default=None, max_length=64)
    issue_types: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    is_active: bool = Field(default=True, index=True)
    sort_order: int = Field(default=0)
    updated_at: datetime = Field(default_factory=utc_now, index=True)

    class Config:
        from_attributes = True
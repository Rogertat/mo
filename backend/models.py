from sqlalchemy import Column, Integer, String, DateTime, Boolean, desc,Index 
from datetime import datetime
from database import Base

# User model
class UserDB(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    role = Column(String(50), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_date = Column(DateTime, default=datetime.utcnow)

# Define SQLAlchemy models for Projects
class ProjectDB(Base):
    __tablename__ = "projects"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    owner = Column(String(100), default="Ganesh")
    created_date = Column(DateTime, default=datetime.utcnow)
    xdr_status = Column(Integer, default=50)  # Percentage value from 0-100
    tagxpert_status = Column(Integer, default=50)  # Percentage value from 0-100
    project_type = Column(String(50), nullable=False)
    project_name = Column(String(255), nullable=True)
    project_description = Column(String(1000), nullable=True)
    project_industry = Column(String(100), nullable=True)
    project_platform = Column(String(100), nullable=True)
    project_domain_url = Column(String(255), nullable=True)
    project_environment = Column(String(50), nullable=True)
    project_analytics_tool = Column(String(100), nullable=True)

# New model classes for additional tables
class GoalDB(Base):
    __tablename__ = "goals"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class KpiCategoryDB(Base):
    __tablename__ = "kpi_categories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class KpiDB(Base):
    __tablename__ = "kpis"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class MapGoalKpiDB(Base):
    __tablename__ = "map_goal_kpi"
    
    id = Column(Integer, primary_key=True, index=True)
    goal_id_bigint = Column(Integer, nullable=False)
    kpi_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

class TypeDB(Base):
    __tablename__ = "types"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class MetricDB(Base):
    __tablename__ = "metrics"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class DimensionDB(Base):
    __tablename__ = "dimensions"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class EvarDB(Base):
    __tablename__ = "evars"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)
    Context = Column(String(255), nullable=True)
    Adobe_Analytics_Name = Column(String(255), nullable=True)
    Status = Column(String(50), nullable=True)  # ENUM('Enabled', 'Disabled')
    Expiration = Column(String(255), nullable=True)
    Platforms = Column(String(50), nullable=True)  # ENUM('Web', 'App')
    Description = Column(String(1000), nullable=True)
    WhereWhenToSet = Column(String(1000), nullable=True)
    SetExample = Column(String(1000), nullable=True)
    KeyNotes = Column(String(1000), nullable=True)


class PropertyDB(Base):
    __tablename__ = "properties"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    is_active = Column(Boolean, default=True)
    Context = Column(String(255), nullable=True)
    Adobe_Analytics_Name = Column(String(255), nullable=True)
    Status = Column(String(50), nullable=True)  # ENUM('Enabled', 'Disabled')
    Platforms = Column(String(50), nullable=True)  # ENUM('Web', 'App')
    Description = Column(String(1000), nullable=True)
    WhereWhenToSet = Column(String(1000), nullable=True)
    SetExample = Column(String(1000), nullable=True)
    KeyNotes = Column(String(1000), nullable=True)
    ReportsAndAnalytics = Column(String(1000), nullable=True)
    Path = Column(String(50), nullable=True)
# Event Database Model
class EventDB(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True)
    Context = Column(String(255), nullable=True)
    Adobe_Analytics_Name = Column(String(255), nullable=True)
    Status = Column(String(50), nullable=True)  # ENUM('Enabled', 'Disabled')
    Platforms = Column(String(50), nullable=True)  # ENUM('Web', 'App')
    Description = Column(String(1000), nullable=True)
    WhereWhenToSet = Column(String(1000), nullable=True)
    SetExample = Column(String(1000), nullable=True)
    KeyNotes = Column(String(1000), nullable=True)
    Type = Column(String(255), nullable=True)

class MapGoalKpiCategoryDB(Base):
    __tablename__ = "map_goal_kpi_category"
    
    id = Column(Integer, primary_key=True, index=True)
    goal_id_bigint = Column(Integer, nullable=False)
    kpi_category_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

class MapKpiCategoryKpiDB(Base):
    __tablename__ = "map_kpi_category_kpi"
    
    id = Column(Integer, primary_key=True, index=True)
    kpi_category_id_bigint = Column(Integer, nullable=False)
    kpi_id_bigint = Column(Integer, nullable=False)
    kpi_goal_id = Column(Integer, nullable=True)  # New column
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

# KPI to Metric mapping table
class MapKpiMetricDB(Base):
    __tablename__ = "map_kpi_metric"
    
    id = Column(Integer, primary_key=True, index=True)
    kpi_id_bigint = Column(Integer, nullable=False)
    metric_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

# KPI to Dimension mapping table
class MapKpiDimensionDB(Base):
    __tablename__ = "map_kpi_dimension"
    
    id = Column(Integer, primary_key=True, index=True)
    kpi_id_bigint = Column(Integer, nullable=False)
    dimension_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

# Metric to Event mapping table
class MapMetricEventDB(Base):
    __tablename__ = "map_metric_event"
    
    id = Column(Integer, primary_key=True, index=True)
    metric_id_bigint = Column(Integer, nullable=False)
    event_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

# Dimension to eVar mapping table
class MapDimensionEvarDB(Base):
    __tablename__ = "map_dimension_evar"
    
    id = Column(Integer, primary_key=True, index=True)
    dimension_id_bigint = Column(Integer, nullable=False)
    evar_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

# Dimension to Property mapping table
class MapDimensionPropertyDB(Base):
    __tablename__ = "map_dimension_property"
    
    id = Column(Integer, primary_key=True, index=True)
    dimension_id_bigint = Column(Integer, nullable=False)
    property_id_bigint = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)
    
class MapGoalKpiCategoryKpiDB(Base):
    __tablename__ = "map_goal_kpi_category_kpi"
    
    id = Column(Integer, primary_key=True, index=True)
    goal_id_bigint = Column(Integer, nullable=False)
    kpi_category_id_bigint = Column(Integer, nullable=False)
    kpi_id_bigint = Column(Integer, nullable=False)
    
    # Optional additional fields
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)
    updated_date = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Foreign key relationships (optional but recommended)
    # __table_args__ = (
    #     ForeignKey('goals.id', name='fk_map_goal', ondelete='CASCADE'),
    #     ForeignKey('kpi_categories.id', name='fk_map_kpi_category', ondelete='CASCADE'),
    #     ForeignKey('kpis.id', name='fk_map_kpi', ondelete='CASCADE'),
    #     Index('idx_goal_category_kpi', 'goal_id_bigint', 'kpi_category_id_bigint', 'kpi_id_bigint', unique=True)
    # )

# Add this to your models.py file after all the other models

# First, let's update the KpiStructuredDetailsDB model in models.py to include all the necessary columns

class KpiStructuredDetailsDB(Base):
    __tablename__ = "kpi_structured_details"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # KPI details
    kpi_id = Column(Integer, nullable=False)
    kpi_name = Column(String(255), nullable=False)
    is_kpi_active = Column(Boolean, default=True)
    
    # Project details
    project_id = Column(Integer, nullable=False)
    project_title = Column(String(255), nullable=True)
    project_owner = Column(String(100), nullable=True)
    project_type = Column(String(50), nullable=True)
    project_industry = Column(String(100), nullable=True)
    project_platform = Column(String(100), nullable=True)
    project_environment = Column(String(50), nullable=True)
    project_analytics_tool = Column(String(100), nullable=True)
    
    # KPI Category mapping
    kpi_category_id = Column(Integer, nullable=True)
    kpi_category_name = Column(String(255), nullable=True)
    
    # Goal mapping
    goal_id = Column(Integer, nullable=True)
    goal_name = Column(String(255), nullable=True)
    
    # Metric details
    metric_id = Column(Integer, nullable=False)
    metric_name = Column(String(255), nullable=False)
    is_metric_active = Column(Boolean, default=True)
    events_count = Column(Integer, default=0)
    
    # Dimension details
    dimension_id = Column(Integer, nullable=False)
    dimension_name = Column(String(255), nullable=False)
    is_dimension_active = Column(Boolean, default=True)
    evars_count = Column(Integer, default=0)
    properties_count = Column(Integer, default=0)
    
    # Event details (main event for the metric)
    event_id = Column(Integer, nullable=True)
    event_name = Column(String(255), nullable=True)
    event_type = Column(String(100), nullable=True)
    
    # eVar details (main eVar for the dimension)
    evar_id = Column(Integer, nullable=True)
    evar_name = Column(String(255), nullable=True)
    
    # Property details (main property for the dimension)
    property_id = Column(Integer, nullable=True)
    property_name = Column(String(255), nullable=True)
    
    created_date = Column(DateTime, default=datetime.utcnow)
    updated_date = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Composite index for faster lookups
    __table_args__ = (
        Index('idx_kpi_project_metric_dimension', 'kpi_id', 'project_id', 'metric_id', 'dimension_id'),
    )
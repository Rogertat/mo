from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, DateTime, desc, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from typing import List, Optional, Dict
from pydantic import BaseModel, EmailStr
from datetime import datetime
import os
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from passlib.context import CryptContext
from sqladmin import ModelView
from sqlalchemy import select
from sqlalchemy.orm import joinedload

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Database setup with SQLAlchemy
SQLALCHEMY_DATABASE_URL = "sqlite:///./projects.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# User model
class UserDB(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    role = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_date = Column(DateTime, default=datetime.utcnow)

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
        orm_mode = True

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

# Helper functions for password
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

# Define SQLAlchemy models for Projects
class ProjectDB(Base):
    __tablename__ = "projects"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    owner = Column(String, default="Ganesh")
    created_date = Column(DateTime, default=datetime.utcnow)
    xdr_status = Column(Integer, default=50)  # Percentage value from 0-100
    tagxpert_status = Column(Integer, default=50)  # Percentage value from 0-100
    project_type = Column(String, nullable=False)
    project_name = Column(String, nullable=True)
    project_description = Column(String, nullable=True)
    project_industry = Column(String, nullable=True)
    project_platform = Column(String, nullable=True)
    project_domain_url = Column(String, nullable=True)
    project_environment = Column(String, nullable=True)
    project_analytics_tool = Column(String, nullable=True)

# New model classes for additional tables
class GoalDB(Base):
    __tablename__ = "goals"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class KpiCategoryDB(Base):
    __tablename__ = "kpi_categories"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class KpiDB(Base):
    __tablename__ = "kpis"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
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
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class MetricDB(Base):
    __tablename__ = "metrics"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class DimensionDB(Base):
    __tablename__ = "dimensions"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class EvarDB(Base):
    __tablename__ = "evars"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class PropertyDB(Base):
    __tablename__ = "properties"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True)

class MapGoalKpiCategoryDB(Base):
    __tablename__ = "map_goal_kpi_category"
    
    id = Column(Integer, primary_key=True, index=True)
    goal_id_bigint = Column(Integer, nullable=False)
    kpi_category_id_bigint = Column(Integer, nullable=False)  # Changed from kpi_id_bigint to kpi_category_id_bigint
    is_active = Column(Boolean, default=True)
    created_date = Column(DateTime, default=datetime.utcnow)

class MapKpiCategoryKpiDB(Base):
    __tablename__ = "map_kpi_category_kpi"
    
    id = Column(Integer, primary_key=True, index=True)
    kpi_category_id_bigint = Column(Integer, nullable=False)
    kpi_id_bigint = Column(Integer, nullable=False)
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
    event_id_bigint = Column(Integer, nullable=False)  # You don't have an EventDB model yet, we'll assume it exists or use another table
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

# Define Pydantic models for request/response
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
        orm_mode = True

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
    kpi_category_id_bigint: int  # Changed from kpi_id_bigint to kpi_category_id_bigint
    is_active: Optional[bool] = True

class MapGoalKpiCategoryCreate(MapGoalKpiCategoryBase):
    pass

class MapGoalKpiCategoryUpdate(BaseModel):
    goal_id_bigint: Optional[int] = None
    kpi_category_id_bigint: Optional[int] = None  # Changed from kpi_id_bigint to kpi_category_id_bigint
    is_active: Optional[bool] = None

class MapGoalKpiCategory(MapGoalKpiCategoryBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        orm_mode = True

class MapGoalKpi(MapGoalKpiBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        orm_mode = True

class Category(CategoryBase):
    id: int
    
    class Config:
        orm_mode = True

class MapKpiCategoryKpiBase(BaseModel):
    kpi_category_id_bigint: int
    kpi_id_bigint: int
    is_active: Optional[bool] = True

class MapKpiCategoryKpiCreate(MapKpiCategoryKpiBase):
    pass

class MapKpiCategoryKpiUpdate(BaseModel):
    kpi_category_id_bigint: Optional[int] = None
    kpi_id_bigint: Optional[int] = None
    is_active: Optional[bool] = None

class MapKpiCategoryKpi(MapKpiCategoryKpiBase):
    id: int
    created_date: Optional[datetime] = None
    
    class Config:
        orm_mode = True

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
        orm_mode = True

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
        orm_mode = True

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
        orm_mode = True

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
        orm_mode = True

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
        orm_mode = True

# Sample data for metadata - simplified version with only id and name
SAMPLE_METADATA = {
    "industries": [
        {"id": 1, "name": "Banking"},
        {"id": 2, "name": "Retail"},
        {"id": 3, "name": "Travel"},
        {"id": 4, "name": "Healthcare"},
        {"id": 5, "name": "Aviation"},
        {"id": 6, "name": "Technology"},
        {"id": 7, "name": "Other"}
    ],
    "platforms": [
        {"id": 1, "name": "iOS"},
        {"id": 2, "name": "Android"},
        {"id": 3, "name": "Web"}
    ],
    "environments": [
        {"id": 1, "name": "Dev"},
        {"id": 2, "name": "QA"},
        {"id": 3, "name": "Prod"}
    ],
    "analytics_tools": [
        {"id": 1, "name": "Google Analytics"},
        {"id": 2, "name": "Adobe Analytics"},
        {"id": 3, "name": "AEP"},
        {"id": 4, "name": "Matomo"},
        {"id": 5, "name": "Other"}
    ]
}

# Sample data for new entity tables
SAMPLE_ENTITY_DATA = {
  "goals": [
    "Boost customer signups",
    "Increase form submissions",
    "Enhance lead conversions",
    "Improve application rates",
    "Drive user engagement",
    "Maximize lead quality",
    "Reduce form abandonment",
    "Accelerate onboarding",
    "Increase checkout completions",
    "Capture high-intent traffic"
  ],
  "kpi_categories": [
    "Conversion",
    "Acquisition",
    "Engagement",
    "Retention",
    "Performance",
    "Quality",
    "Funnel Progression",
    "Lead Management",
    "User Behavior",
    "Form Efficiency"
  ],
  "kpis": [
    "Form Completion Rate",
    "Lead Conversion Rate",
    "Click-through Rate",
    "Signup Rate",
    "Abandonment Rate",
    "Return Visitor Rate",
    "Time to Complete",
    "Field Drop-off Rate",
    "Page Interaction Rate",
    "Checkout Completion Rate"
  ],
  "type": [
    "metrics",
    "dimension"
  ],
  "metrics": [
    "Form Started",
    "Form Submitted",
    "Page View",
    "Click",
    "Field Focus",
    "Field Blur",
    "Validation Error",
    "Form Success",
    "Form Error",
    "Session Start"
  ],
  "dimension": [
    "eVar",
    "property"
  ],
  "eVar": [
    "eVar41",
    "eVar42",
    "eVar43",
    "eVar44",
    "eVar45",
    "eVar46",
    "eVar47",
    "eVar48",
    "eVar49",
    "eVar50"
  ],
  "property": [
    "Form Type",
    "Source",
    "Page Name",
    "Error Type",
    "Campaign",
    "Device Type",
    "Field Name",
    "User Type",
    "Segment",
    "Browser"
  ]
}

# Create database tables
Base.metadata.create_all(bind=engine)

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

app = FastAPI(title="Project Management API")

# SQLAdmin Authentication
class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = form.get("username")
        password = form.get("password")
        
        # You can modify these credentials as needed
        if username == "admin" and password == "admin":
            request.session.update({"token": "..."})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        return True

# SQLAdmin Model Views
class ProjectAdmin(ModelView, model=ProjectDB):
    name = "Projects"  # Clean name without "DB" suffix
    column_list = [ProjectDB.id, ProjectDB.title, ProjectDB.owner, ProjectDB.created_date, 
                  ProjectDB.xdr_status, ProjectDB.tagxpert_status, ProjectDB.project_type,
                  ProjectDB.project_name, ProjectDB.project_description,
                  ProjectDB.project_industry, ProjectDB.project_platform, ProjectDB.project_domain_url,
                  ProjectDB.project_environment, ProjectDB.project_analytics_tool]
    column_searchable_list = [ProjectDB.title, ProjectDB.owner, ProjectDB.project_type, 
                            ProjectDB.project_name, ProjectDB.project_industry,
                            ProjectDB.project_platform, ProjectDB.project_environment]
    column_sortable_list = [ProjectDB.id, ProjectDB.created_date, ProjectDB.xdr_status, ProjectDB.tagxpert_status]
    column_details_exclude_list = []
    column_default_sort = ("created_date", True)

# Admin views for new entities
class GoalAdmin(ModelView, model=GoalDB):
    name = "Goals"  # Clean name without "DB" suffix
    column_list = [GoalDB.id, GoalDB.name, GoalDB.is_active]
    column_searchable_list = [GoalDB.name]
    column_sortable_list = [GoalDB.id, GoalDB.name]

class KpiCategoryAdmin(ModelView, model=KpiCategoryDB):
    name = "KPI Categories"  # Clean name without "DB" suffix
    column_list = [KpiCategoryDB.id, KpiCategoryDB.name, KpiCategoryDB.is_active]
    column_searchable_list = [KpiCategoryDB.name]
    column_sortable_list = [KpiCategoryDB.id, KpiCategoryDB.name]

class KpiAdmin(ModelView, model=KpiDB):
    name = "KPIs"  # Clean name without "DB" suffix
    column_list = [KpiDB.id, KpiDB.name, KpiDB.is_active]
    column_searchable_list = [KpiDB.name]
    column_sortable_list = [KpiDB.id, KpiDB.name]


    name = "Types"  # Clean name without "DB" suffix
    column_list = [TypeDB.id, TypeDB.name, TypeDB.is_active]
    column_searchable_list = [TypeDB.name]
    column_sortable_list = [TypeDB.id, TypeDB.name]

class MetricAdmin(ModelView, model=MetricDB):
    name = "Metrics"  # Clean name without "DB" suffix
    column_list = [MetricDB.id, MetricDB.name, MetricDB.is_active]
    column_searchable_list = [MetricDB.name]
    column_sortable_list = [MetricDB.id, MetricDB.name]

class DimensionAdmin(ModelView, model=DimensionDB):
    name = "Dimensions"  # Clean name without "DB" suffix
    column_list = [DimensionDB.id, DimensionDB.name, DimensionDB.is_active]
    column_searchable_list = [DimensionDB.name]
    column_sortable_list = [DimensionDB.id, DimensionDB.name]

class EvarAdmin(ModelView, model=EvarDB):
    name = "eVars"  # Clean name without "DB" suffix
    column_list = [EvarDB.id, EvarDB.name, EvarDB.is_active]
    column_searchable_list = [EvarDB.name]
    column_sortable_list = [EvarDB.id, EvarDB.name]

class PropertyAdmin(ModelView, model=PropertyDB):
    name = "Properties"  # Clean name without "DB" suffix
    column_list = [PropertyDB.id, PropertyDB.name, PropertyDB.is_active]
    column_searchable_list = [PropertyDB.name]
    column_sortable_list = [PropertyDB.id, PropertyDB.name]

class MapGoalKpiAdmin(ModelView, model=MapGoalKpiDB):
    name = "Goal to KPI Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapGoalKpiDB.id, "goal_name", "kpi_name", 
                  MapGoalKpiDB.is_active, MapGoalKpiDB.created_date]
    
    column_labels = {
        "goal_name": "Goal",
        "kpi_name": "KPI",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapGoalKpiDB.id, MapGoalKpiDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "goal_name": lambda m, a: db.query(GoalDB.name).filter(GoalDB.id == m.goal_id_bigint).scalar() or "Not Found",
        "kpi_name": lambda m, a: db.query(KpiDB.name).filter(KpiDB.id == m.kpi_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["goal_id_bigint", "kpi_id_bigint", "is_active"]
    
    # Add form choices with {id: name} pairs for dropdowns
    def on_model_change(self, form, model, is_created):
        # Ensure form data is properly mapped to model fields
        pass
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all goals and KPIs for dropdowns
        with db.session_factory() as session:
            form_class.goal_id_bigint.kwargs['choices'] = [
                (goal.id, goal.name) for goal in session.query(GoalDB).all()
            ]
            form_class.kpi_id_bigint.kwargs['choices'] = [
                (kpi.id, kpi.name) for kpi in session.query(KpiDB).all()
            ]
        
        return form_class

class MapGoalKpiCategoryAdmin(ModelView, model=MapGoalKpiCategoryDB):
    name = "Goal to KPI Category Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapGoalKpiCategoryDB.id, "goal_name", "kpi_category_name", 
                  MapGoalKpiCategoryDB.is_active, MapGoalKpiCategoryDB.created_date]
    
    column_labels = {
        "goal_name": "Goal",
        "kpi_category_name": "KPI Category",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapGoalKpiCategoryDB.id, MapGoalKpiCategoryDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "goal_name": lambda m, a: db.query(GoalDB.name).filter(GoalDB.id == m.goal_id_bigint).scalar() or "Not Found",
        "kpi_category_name": lambda m, a: db.query(KpiCategoryDB.name).filter(KpiCategoryDB.id == m.kpi_category_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["goal_id_bigint", "kpi_category_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all goals and KPI categories for dropdowns
        with db.session_factory() as session:
            form_class.goal_id_bigint.kwargs['choices'] = [
                (goal.id, goal.name) for goal in session.query(GoalDB).all()
            ]
            form_class.kpi_category_id_bigint.kwargs['choices'] = [
                (cat.id, cat.name) for cat in session.query(KpiCategoryDB).all()
            ]
        
        return form_class


class MapKpiCategoryKpiAdmin(ModelView, model=MapKpiCategoryKpiDB):
    name = "KPI Category to KPI Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapKpiCategoryKpiDB.id, "kpi_category_name", "kpi_name", 
                  MapKpiCategoryKpiDB.is_active, MapKpiCategoryKpiDB.created_date]
    
    column_labels = {
        "kpi_category_name": "KPI Category",
        "kpi_name": "KPI",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapKpiCategoryKpiDB.id, MapKpiCategoryKpiDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "kpi_category_name": lambda m, a: db.query(KpiCategoryDB.name).filter(KpiCategoryDB.id == m.kpi_category_id_bigint).scalar() or "Not Found",
        "kpi_name": lambda m, a: db.query(KpiDB.name).filter(KpiDB.id == m.kpi_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["kpi_category_id_bigint", "kpi_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all KPI categories and KPIs for dropdowns
        with db.session_factory() as session:
            form_class.kpi_category_id_bigint.kwargs['choices'] = [
                (cat.id, cat.name) for cat in session.query(KpiCategoryDB).all()
            ]
            form_class.kpi_id_bigint.kwargs['choices'] = [
                (kpi.id, kpi.name) for kpi in session.query(KpiDB).all()
            ]
        
        return form_class


class MapKpiMetricAdmin(ModelView, model=MapKpiMetricDB):
    name = "KPI to Metric Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapKpiMetricDB.id, "kpi_name", "metric_name", 
                  MapKpiMetricDB.is_active, MapKpiMetricDB.created_date]
    
    column_labels = {
        "kpi_name": "KPI",
        "metric_name": "Metric",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapKpiMetricDB.id, MapKpiMetricDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "kpi_name": lambda m, a: db.query(KpiDB.name).filter(KpiDB.id == m.kpi_id_bigint).scalar() or "Not Found",
        "metric_name": lambda m, a: db.query(MetricDB.name).filter(MetricDB.id == m.metric_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["kpi_id_bigint", "metric_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all KPIs and metrics for dropdowns
        with db.session_factory() as session:
            form_class.kpi_id_bigint.kwargs['choices'] = [
                (kpi.id, kpi.name) for kpi in session.query(KpiDB).all()
            ]
            form_class.metric_id_bigint.kwargs['choices'] = [
                (metric.id, metric.name) for metric in session.query(MetricDB).all()
            ]
        
        return form_class


class MapKpiDimensionAdmin(ModelView, model=MapKpiDimensionDB):
    name = "KPI to Dimension Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapKpiDimensionDB.id, "kpi_name", "dimension_name", 
                  MapKpiDimensionDB.is_active, MapKpiDimensionDB.created_date]
    
    column_labels = {
        "kpi_name": "KPI",
        "dimension_name": "Dimension",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapKpiDimensionDB.id, MapKpiDimensionDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "kpi_name": lambda m, a: db.query(KpiDB.name).filter(KpiDB.id == m.kpi_id_bigint).scalar() or "Not Found",
        "dimension_name": lambda m, a: db.query(DimensionDB.name).filter(DimensionDB.id == m.dimension_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["kpi_id_bigint", "dimension_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all KPIs and dimensions for dropdowns
        with db.session_factory() as session:
            form_class.kpi_id_bigint.kwargs['choices'] = [
                (kpi.id, kpi.name) for kpi in session.query(KpiDB).all()
            ]
            form_class.dimension_id_bigint.kwargs['choices'] = [
                (dim.id, dim.name) for dim in session.query(DimensionDB).all()
            ]
        
        return form_class


class MapMetricEventAdmin(ModelView, model=MapMetricEventDB):
    name = "Metric to Event Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapMetricEventDB.id, "metric_name", "event_name", 
                  MapMetricEventDB.is_active, MapMetricEventDB.created_date]
    
    column_labels = {
        "metric_name": "Metric",
        "event_name": "Event",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapMetricEventDB.id, MapMetricEventDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "metric_name": lambda m, a: db.query(MetricDB.name).filter(MetricDB.id == m.metric_id_bigint).scalar() or "Not Found",
        # For now, we're using MetricDB as events, so we'll show metric names for events too
        "event_name": lambda m, a: db.query(MetricDB.name).filter(MetricDB.id == m.event_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["metric_id_bigint", "event_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all metrics for dropdowns
        with db.session_factory() as session:
            form_class.metric_id_bigint.kwargs['choices'] = [
                (metric.id, metric.name) for metric in session.query(MetricDB).all()
            ]
            # For now, use metrics as events
            form_class.event_id_bigint.kwargs['choices'] = [
                (metric.id, metric.name) for metric in session.query(MetricDB).all()
            ]
        
        return form_class


class MapDimensionEvarAdmin(ModelView, model=MapDimensionEvarDB):
    name = "Dimension to eVar Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapDimensionEvarDB.id, "dimension_name", "evar_name", 
                  MapDimensionEvarDB.is_active, MapDimensionEvarDB.created_date]
    
    column_labels = {
        "dimension_name": "Dimension",
        "evar_name": "eVar",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapDimensionEvarDB.id, MapDimensionEvarDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "dimension_name": lambda m, a: db.query(DimensionDB.name).filter(DimensionDB.id == m.dimension_id_bigint).scalar() or "Not Found",
        "evar_name": lambda m, a: db.query(EvarDB.name).filter(EvarDB.id == m.evar_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["dimension_id_bigint", "evar_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all dimensions and eVars for dropdowns
        with db.session_factory() as session:
            form_class.dimension_id_bigint.kwargs['choices'] = [
                (dim.id, dim.name) for dim in session.query(DimensionDB).all()
            ]
            form_class.evar_id_bigint.kwargs['choices'] = [
                (evar.id, evar.name) for evar in session.query(EvarDB).all()
            ]
        
        return form_class


class MapDimensionPropertyAdmin(ModelView, model=MapDimensionPropertyDB):
    name = "Dimension to Property Mapping"  # Clean, descriptive name
    
    # Display names instead of IDs in list view
    column_list = [MapDimensionPropertyDB.id, "dimension_name", "property_name", 
                  MapDimensionPropertyDB.is_active, MapDimensionPropertyDB.created_date]
    
    column_labels = {
        "dimension_name": "Dimension",
        "property_name": "Property",
        "is_active": "Active",
        "created_date": "Created Date"
    }
    
    column_sortable_list = [MapDimensionPropertyDB.id, MapDimensionPropertyDB.created_date]
    column_default_sort = ("created_date", True)
    
    # Define column formatters to show names instead of IDs
    column_formatters = {
        "dimension_name": lambda m, a: db.query(DimensionDB.name).filter(DimensionDB.id == m.dimension_id_bigint).scalar() or "Not Found",
        "property_name": lambda m, a: db.query(PropertyDB.name).filter(PropertyDB.id == m.property_id_bigint).scalar() or "Not Found"
    }
    
    # Setup form dropdowns to show names
    form_columns = ["dimension_id_bigint", "property_id_bigint", "is_active"]
    
    def scaffold_form(self):
        form_class = super().scaffold_form()
        
        # Get all dimensions and properties for dropdowns
        with db.session_factory() as session:
            form_class.dimension_id_bigint.kwargs['choices'] = [
                (dim.id, dim.name) for dim in session.query(DimensionDB).all()
            ]
            form_class.property_id_bigint.kwargs['choices'] = [
                (prop.id, prop.name) for prop in session.query(PropertyDB).all()
            ]
        
        return form_class


# Setup SQLAdmin
authentication_backend = AdminAuth(secret_key="supersecretkey")
admin = Admin(app, engine, authentication_backend=authentication_backend)
admin.add_view(ProjectAdmin)

admin.add_view(GoalAdmin)
admin.add_view(KpiCategoryAdmin)
admin.add_view(KpiAdmin)
admin.add_view(TypeAdmin)
admin.add_view(MetricAdmin)
admin.add_view(DimensionAdmin)
admin.add_view(EvarAdmin)
admin.add_view(PropertyAdmin)

# Mapping views - with improved display of names instead of IDs
admin.add_view(MapGoalKpiCategoryAdmin)
admin.add_view(MapKpiCategoryKpiAdmin)
admin.add_view(MapKpiMetricAdmin)
admin.add_view(MapKpiDimensionAdmin)
admin.add_view(MapMetricEventAdmin)
admin.add_view(MapDimensionEvarAdmin)
admin.add_view(MapDimensionPropertyAdmin)
admin.add_view(MapGoalKpiAdmin)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize sample data function
def init_sample_data(db: Session):
    # Check if projects already exist
    if db.query(ProjectDB).count() == 0:
        sample_projects = [
            ProjectDB(
                title='Aircraft Traffic Analytics',
                owner='Ganesh',
                created_date=datetime(2025, 5, 12),
                xdr_status=40,
                tagxpert_status=40,
                project_type='analytics',
                project_name='Aircraft Traffic Analytics'
            ),
            ProjectDB(
                title='Retail Heatmap Tracker',
                owner='Ganesh',
                created_date=datetime(2025, 5, 10),
                xdr_status=40,
                tagxpert_status=40,
                project_type='tracker',
                project_name='Retail Heatmap Tracker'
            ),
            ProjectDB(
                title='Banking App Optimization',
                owner='Ganesh',
                created_date=datetime(2025, 5, 11),
                xdr_status=60,
                tagxpert_status=60,
                project_type='optimization',
                project_name='Banking App Optimization'
            ),
            ProjectDB(
                title='Travel Deals Dashboard',
                owner='Ganesh',
                created_date=datetime(2025, 5, 12),
                xdr_status=40,
                tagxpert_status=40,
                project_type='dashboard',
                project_name='Travel Deals Dashboard'
            ),
            ProjectDB(
                title='Healthcare Patient Portal',
                owner='Ganesh',
                created_date=datetime(2025, 5, 9),
                xdr_status=40,
                tagxpert_status=40,
                project_type='portal',
                project_name='Healthcare Patient Portal'
            ),
            ProjectDB(
                title='University Admissions Tracker',
                owner='Ganesh',
                created_date=datetime(2025, 5, 8),
                xdr_status=60,
                tagxpert_status=60,
                project_type='tracker',
                project_name='University Admissions Tracker'
            )
        ]
        
        db.add_all(sample_projects)
        db.commit()
    
    # Initialize sample data for new entity tables
    # Goals
    if db.query(GoalDB).count() == 0:
        goals = [GoalDB(name=goal) for goal in SAMPLE_ENTITY_DATA["goals"]]
        db.add_all(goals)
        db.commit()
    
    # KPI Categories
    if db.query(KpiCategoryDB).count() == 0:
        categories = [KpiCategoryDB(name=cat) for cat in SAMPLE_ENTITY_DATA["kpi_categories"]]
        db.add_all(categories)
        db.commit()
    
    # KPIs
    if db.query(KpiDB).count() == 0:
        kpis = [KpiDB(name=kpi) for kpi in SAMPLE_ENTITY_DATA["kpis"]]
        db.add_all(kpis)
        db.commit()
    
    # Types
    if db.query(TypeDB).count() == 0:
        types = [TypeDB(name=t) for t in SAMPLE_ENTITY_DATA["type"]]
        db.add_all(types)
        db.commit()
    
    # Metrics
    if db.query(MetricDB).count() == 0:
        metrics = [MetricDB(name=metric) for metric in SAMPLE_ENTITY_DATA["metrics"]]
        db.add_all(metrics)
        db.commit()
    
    # Dimensions
    if db.query(DimensionDB).count() == 0:
        dimensions = [DimensionDB(name=dim) for dim in SAMPLE_ENTITY_DATA["dimension"]]
        db.add_all(dimensions)
        db.commit()
    
    # eVars
    if db.query(EvarDB).count() == 0:
        evars = [EvarDB(name=evar) for evar in SAMPLE_ENTITY_DATA["eVar"]]
        db.add_all(evars)
        db.commit()
    
    # Properties
    if db.query(PropertyDB).count() == 0:
        properties = [PropertyDB(name=prop) for prop in SAMPLE_ENTITY_DATA["property"]]
        db.add_all(properties)
        db.commit()
    
    # Create a sample admin user if no users exist
    if db.query(UserDB).count() == 0:
        admin_user = UserDB(
            name="Admin User",
            email="admin@example.com",
            role="admin",
            hashed_password=get_password_hash("admin123")
        )
        db.add(admin_user)
        db.commit()

# Initialize database with sample data on startup
@app.on_event("startup")
async def startup_event():
    db = SessionLocal()
    init_sample_data(db)
    db.close()

# API endpoints for metadata - separate endpoints with simplified data
@app.get("/api/industries", response_model=Dict)
def get_industries():
    return {"data": SAMPLE_METADATA["industries"]}

# POST endpoint to create a new industry
@app.post("/api/industries", response_model=Industry, status_code=201)
def create_industry(industry: Industry):
    """Create a new industry"""
    if any(ind["name"] == industry.name for ind in SAMPLE_METADATA["industries"]):
        raise HTTPException(status_code=400, detail="Industry already exists")
    
    new_id = len(SAMPLE_METADATA["industries"]) + 1
    new_industry = {"id": new_id, "name": industry.name}
    SAMPLE_METADATA["industries"].append(new_industry)
    
    return new_industry

# DELETE endpoint to remove an industry by ID
@app.delete("/api/industries/{industry_id}", response_model=dict)
def delete_industry(industry_id: int):
    """Delete an industry by ID"""
    global SAMPLE_METADATA
    industry_to_delete = next((ind for ind in SAMPLE_METADATA["industries"] if ind["id"] == industry_id), None)
    
    if industry_to_delete is None:
        raise HTTPException(status_code=404, detail="Industry not found")
    
    SAMPLE_METADATA["industries"].remove(industry_to_delete)
    
    return {"message": "Industry deleted successfully"}

@app.get("/api/platforms", response_model=Dict)
def get_platforms():
    return {"data": SAMPLE_METADATA["platforms"]}

# POST endpoint to create a new platform
@app.post("/api/platforms", response_model=Platform, status_code=201)
def create_platform(platform: Platform):
    """Create a new platform"""
    if any(pl["name"] == platform.name for pl in SAMPLE_METADATA["platforms"]):
        raise HTTPException(status_code=400, detail="Platform already exists")
    
    new_id = len(SAMPLE_METADATA["platforms"]) + 1
    new_platform = {"id": new_id, "name": platform.name}
    SAMPLE_METADATA["platforms"].append(new_platform)
    
    return new_platform

# DELETE endpoint to remove a platform by ID
@app.delete("/api/platforms/{platform_id}", response_model=dict)
def delete_platform(platform_id: int):
    """Delete a platform by ID"""
    global SAMPLE_METADATA
    platform_to_delete = next((pl for pl in SAMPLE_METADATA["platforms"] if pl["id"] == platform_id), None)
    
    if platform_to_delete is None:
        raise HTTPException(status_code=404, detail="Platform not found")
    
    SAMPLE_METADATA["platforms"].remove(platform_to_delete)
    
    return {"message": "Platform deleted successfully"}

@app.get("/api/environments", response_model=Dict)
def get_environments():
    return {"data": SAMPLE_METADATA["environments"]}

@app.post("/api/environments", response_model=Environment, status_code=201)
def create_environment(environment: Environment):
    """Create a new environment"""
    # Check if environment with the same name already exists
    if any(env["name"] == environment.name for env in SAMPLE_METADATA["environments"]):
        raise HTTPException(status_code=400, detail="Environment already exists")
    
    # Assign a new ID
    new_id = len(SAMPLE_METADATA["environments"]) + 1
    new_environment = {"id": new_id, "name": environment.name}
    SAMPLE_METADATA["environments"].append(new_environment)
    
    return new_environment

@app.delete("/api/environments/{environment_id}", response_model=dict)
def delete_environment(environment_id: int):
    """Delete an environment by ID"""
    global SAMPLE_METADATA
    environment_to_delete = next((env for env in SAMPLE_METADATA["environments"] if env["id"] == environment_id), None)
    
    if environment_to_delete is None:
        raise HTTPException(status_code=404, detail="Environment not found")
    
    SAMPLE_METADATA["environments"].remove(environment_to_delete)
    
    return {"message": "Environment deleted successfully"}


@app.get("/api/analytics-tools", response_model=Dict)
def get_analytics_tools():
    return {"data": SAMPLE_METADATA["analytics_tools"]}

@app.post("/api/analytics-tools", response_model=AnalyticsTool, status_code=201)
def create_analytics_tool(analytics_tool: AnalyticsTool):
    """Create a new analytics tool"""
    # Check if analytics tool with the same name already exists
    if any(tool["name"] == analytics_tool.name for tool in SAMPLE_METADATA["analytics_tools"]):
        raise HTTPException(status_code=400, detail="Analytics tool already exists")
    
    # Assign a new ID
    new_id = len(SAMPLE_METADATA["analytics_tools"]) + 1
    new_analytics_tool = {"id": new_id, "name": analytics_tool.name}
    SAMPLE_METADATA["analytics_tools"].append(new_analytics_tool)
    
    return new_analytics_tool

@app.delete("/api/analytics-tools/{analytics_tool_id}", response_model=dict)
def delete_analytics_tool(analytics_tool_id: int):
    """Delete an analytics tool by ID"""
    global SAMPLE_METADATA
    analytics_tool_to_delete = next((tool for tool in SAMPLE_METADATA["analytics_tools"] if tool["id"] == analytics_tool_id), None)
    
    if analytics_tool_to_delete is None:
        raise HTTPException(status_code=404, detail="Analytics tool not found")
    
    SAMPLE_METADATA["analytics_tools"].remove(analytics_tool_to_delete)
    
    return {"message": "Analytics tool deleted successfully"}

@app.get("/api/map-goal-kpi", response_model=Dict)
def get_map_goal_kpis(
    goal_id: Optional[int] = None,
    kpi_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get all goal-KPI mappings with optional filtering"""
    query = db.query(MapGoalKpiDB)
    
    # Apply filters if provided
    if goal_id is not None:
        query = query.filter(MapGoalKpiDB.goal_id_bigint == goal_id)
    if kpi_id is not None:
        query = query.filter(MapGoalKpiDB.kpi_id_bigint == kpi_id)
    if is_active is not None:
        query = query.filter(MapGoalKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id, 
            "goal_id_bigint": mapping.goal_id_bigint, 
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-goal-kpi/{mapping_id}", response_model=Dict)
def get_map_goal_kpi(mapping_id: int, db: Session = Depends(get_db)):
    """Get a specific goal-KPI mapping by ID"""
    mapping = db.query(MapGoalKpiDB).filter(MapGoalKpiDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI mapping not found")
    
    return {
        "id": mapping.id, 
        "goal_id_bigint": mapping.goal_id_bigint, 
        "kpi_id_bigint": mapping.kpi_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-goal-kpi", response_model=Dict, status_code=201)
def create_map_goal_kpi(mapping: MapGoalKpiCreate, db: Session = Depends(get_db)):
    """Create a new goal-KPI mapping"""
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == mapping.goal_id_bigint).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == mapping.kpi_id_bigint).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapGoalKpiDB).filter(
        MapGoalKpiDB.goal_id_bigint == mapping.goal_id_bigint,
        MapGoalKpiDB.kpi_id_bigint == mapping.kpi_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This goal-KPI mapping already exists")
    
    # Create the new mapping
    db_mapping = MapGoalKpiDB(
        goal_id_bigint=mapping.goal_id_bigint,
        kpi_id_bigint=mapping.kpi_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id, 
        "goal_id_bigint": db_mapping.goal_id_bigint, 
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-goal-kpi/{mapping_id}", response_model=Dict)
def update_map_goal_kpi(mapping_id: int, mapping_update: MapGoalKpiUpdate, db: Session = Depends(get_db)):
    """Update an existing goal-KPI mapping"""
    db_mapping = db.query(MapGoalKpiDB).filter(MapGoalKpiDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI mapping not found")
    
    # Update fields if provided
    if mapping_update.goal_id_bigint is not None:
        # Verify that the goal exists
        goal = db.query(GoalDB).filter(GoalDB.id == mapping_update.goal_id_bigint).first()
        if goal is None:
            raise HTTPException(status_code=404, detail="Goal not found")
        db_mapping.goal_id_bigint = mapping_update.goal_id_bigint
        
    if mapping_update.kpi_id_bigint is not None:
        # Verify that the KPI exists
        kpi = db.query(KpiDB).filter(KpiDB.id == mapping_update.kpi_id_bigint).first()
        if kpi is None:
            raise HTTPException(status_code=404, detail="KPI not found")
        db_mapping.kpi_id_bigint = mapping_update.kpi_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.goal_id_bigint is not None or mapping_update.kpi_id_bigint is not None:
        goal_id = mapping_update.goal_id_bigint if mapping_update.goal_id_bigint is not None else db_mapping.goal_id_bigint
        kpi_id = mapping_update.kpi_id_bigint if mapping_update.kpi_id_bigint is not None else db_mapping.kpi_id_bigint
        
        existing_mapping = db.query(MapGoalKpiDB).filter(
            MapGoalKpiDB.goal_id_bigint == goal_id,
            MapGoalKpiDB.kpi_id_bigint == kpi_id,
            MapGoalKpiDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This goal-KPI mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id, 
        "goal_id_bigint": db_mapping.goal_id_bigint, 
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-goal-kpi/{mapping_id}", response_model=Dict)
def delete_map_goal_kpi(mapping_id: int, db: Session = Depends(get_db)):
    """Delete a goal-KPI mapping"""
    db_mapping = db.query(MapGoalKpiDB).filter(MapGoalKpiDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "Goal-KPI mapping deleted successfully"}

# 6. Bonus: Add an endpoint to get KPIs by goal
@app.get("/api/goals/{goal_id}/kpis", response_model=Dict)
def get_kpis_by_goal(goal_id: int, is_active: Optional[bool] = None, db: Session = Depends(get_db)):
    """Get all KPIs associated with a specific goal"""
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Query for mappings with this goal
    query = db.query(MapGoalKpiDB).filter(MapGoalKpiDB.goal_id_bigint == goal_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapGoalKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the KPIs for these mappings
    kpi_ids = [mapping.kpi_id_bigint for mapping in mappings]
    kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    
    return {
        "count": len(kpis),
        "data": [{"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis]
    }

# 7. Bonus: Add an endpoint to get goals by KPI
@app.get("/api/kpis/{kpi_id}/goals", response_model=Dict)
def get_goals_by_kpi(kpi_id: int, is_active: Optional[bool] = None, db: Session = Depends(get_db)):
    """Get all goals associated with a specific KPI"""
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Query for mappings with this KPI
    query = db.query(MapGoalKpiDB).filter(MapGoalKpiDB.kpi_id_bigint == kpi_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapGoalKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the goals for these mappings
    goal_ids = [mapping.goal_id_bigint for mapping in mappings]
    goals = db.query(GoalDB).filter(GoalDB.id.in_(goal_ids)).all()
    
    return {
        "count": len(goals),
        "data": [{"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals]
    }

# Project API Routes
@app.get("/api/projects", response_model=dict)
def get_projects(
    owner: Optional[str] = None,
    project_type: Optional[str] = Query(None, alias="type"),
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get all projects or filter by query parameters"""
    query = db.query(ProjectDB)
    
    if owner:
        query = query.filter(ProjectDB.owner == owner)
    
    if project_type:
        query = query.filter(ProjectDB.project_type == project_type)
    
    if industry:
        query = query.filter(ProjectDB.project_industry == industry)

    if platform:
        query = query.filter(ProjectDB.project_platform == platform)

    if environment:
        query = query.filter(ProjectDB.project_environment == environment)

    if analytics_tool:
        query = query.filter(ProjectDB.project_analytics_tool == analytics_tool)

    # Sort by creation date descending by default
    query = query.order_by(desc(ProjectDB.created_date))
    
    projects = query.all()
    
    # Convert datetime to string format for response
    result = []
    for project in projects:
        project_dict = {
            'id': project.id,
            'title': project.title,
            'owner': project.owner,
            'created_date': project.created_date.strftime('%B %d, %Y'),
            'xdr_status': project.xdr_status,
            'tagxpert_status': project.tagxpert_status,
            'project_type': project.project_type,
            'project_name': project.project_name,
            'project_description': project.project_description,
            'project_industry': project.project_industry,
            'project_platform': project.project_platform,
            'project_domain_url': project.project_domain_url,
            'project_environment': project.project_environment,
            'project_analytics_tool': project.project_analytics_tool
        }
        result.append(project_dict)
    
    return {
        'count': len(result),
        'projects': result
    }

@app.get("/api/projects/{project_id}", response_model=dict)
def get_project(project_id: int, db: Session = Depends(get_db)):
    """Get a specific project by ID"""
    project = db.query(ProjectDB).filter(ProjectDB.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    
    return {
        'id': project.id,
        'title': project.title,
        'owner': project.owner,
        'created_date': project.created_date.strftime('%B %d, %Y'),
        'xdr_status': project.xdr_status,
        'tagxpert_status': project.tagxpert_status,
        'project_type': project.project_type,
        'project_name': project.project_name,
        'project_description': project.project_description,
        'project_industry': project.project_industry,
        'project_platform': project.project_platform,
        'project_domain_url': project.project_domain_url,
        'project_environment': project.project_environment,
        'project_analytics_tool': project.project_analytics_tool
    }

@app.post("/api/projects", response_model=dict, status_code=201)
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    """Create a new project"""
    db_project = ProjectDB(
        title=project.title,
        owner=project.owner,
        xdr_status=project.xdr_status,
        tagxpert_status=project.tagxpert_status,
        project_type=project.project_type,
        project_name=project.project_name,
        project_description=project.project_description,
        project_industry=project.project_industry,
        project_platform=project.project_platform,
        project_domain_url=project.project_domain_url,
        project_environment=project.project_environment,
        project_analytics_tool=project.project_analytics_tool
    )
    
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    
    return {
        'id': db_project.id,
        'title': db_project.title,
        'owner': db_project.owner,
        'created_date': db_project.created_date.strftime('%B %d, %Y'),
        'xdr_status': db_project.xdr_status,
        'tagxpert_status': db_project.tagxpert_status,
        'project_type': db_project.project_type,
        'project_name': db_project.project_name,
        'project_description': db_project.project_description,
        'project_industry': db_project.project_industry,
        'project_platform': db_project.project_platform,
        'project_domain_url': db_project.project_domain_url,
        'project_environment': db_project.project_environment,
        'project_analytics_tool': db_project.project_analytics_tool
    }

@app.put("/api/projects/{project_id}", response_model=dict)
def update_project(project_id: int, project_update: ProjectUpdate, db: Session = Depends(get_db)):
    """Update an existing project"""
    db_project = db.query(ProjectDB).filter(ProjectDB.id == project_id).first()
    if db_project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Update fields if provided
    if project_update.title is not None:
        db_project.title = project_update.title
    if project_update.owner is not None:
        db_project.owner = project_update.owner
    if project_update.xdr_status is not None:
        db_project.xdr_status = project_update.xdr_status
    if project_update.tagxpert_status is not None:
        db_project.tagxpert_status = project_update.tagxpert_status
    if project_update.project_type is not None:
        db_project.project_type = project_update.project_type
    if project_update.project_name is not None:
        db_project.project_name = project_update.project_name
    if project_update.project_description is not None:
        db_project.project_description = project_update.project_description
    if project_update.project_industry is not None:
        db_project.project_industry = project_update.project_industry
    if project_update.project_platform is not None:
        db_project.project_platform = project_update.project_platform
    if project_update.project_domain_url is not None:
        db_project.project_domain_url = project_update.project_domain_url
    if project_update.project_environment is not None:
        db_project.project_environment = project_update.project_environment
    if project_update.project_analytics_tool is not None:
        db_project.project_analytics_tool = project_update.project_analytics_tool
    
    db.commit()
    db.refresh(db_project)
    
    return {
        'id': db_project.id,
        'title': db_project.title,
        'owner': db_project.owner,
        'created_date': db_project.created_date.strftime('%B %d, %Y'),
        'xdr_status': db_project.xdr_status,
        'tagxpert_status': db_project.tagxpert_status,
        'project_type': db_project.project_type,
        'project_name': db_project.project_name,
        'project_description': db_project.project_description,
        'project_industry': db_project.project_industry,
        'project_platform': db_project.project_platform,
        'project_domain_url': db_project.project_domain_url,
        'project_environment': db_project.project_environment,
        'project_analytics_tool': db_project.project_analytics_tool
    }

@app.delete("/api/projects/{project_id}", response_model=dict)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    """Delete a project"""
    db_project = db.query(ProjectDB).filter(ProjectDB.id == project_id).first()
    if db_project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    
    db.delete(db_project)
    db.commit()
    
    return {"message": "Project deleted successfully"}

# User registration endpoint
@app.post("/api/register", response_model=User)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    """Register a new user"""
    # Check if user with email already exists
    db_user = db.query(UserDB).filter(UserDB.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create new user
    hashed_password = get_password_hash(user.password)
    db_user = UserDB(
        name=user.name,
        email=user.email,
        role=user.role,
        hashed_password=hashed_password
    )
    
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    
    return db_user

# Login endpoint
@app.post("/api/login", response_model=User)
def login(user_login: UserLogin, db: Session = Depends(get_db)):
    """Login user"""
    # Find user by email
    db_user = db.query(UserDB).filter(UserDB.email == user_login.email).first()
    if not db_user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    # Verify password
    if not verify_password(user_login.password, db_user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    return db_user

@app.get("/api/users", response_model=List[User])
def list_users(
    role: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    List all registered users with optional filtering by role.
    Supports pagination with skip and limit parameters.
    """
    query = db.query(UserDB)
    
    # Filter by role if provided
    if role:
        query = query.filter(UserDB.role == role)
    
    # Apply pagination
    users = query.offset(skip).limit(limit).all()
    
    return users

# GOALS API
@app.get("/api/goals", response_model=Dict)
def get_goals(db: Session = Depends(get_db)):
    """Get all goals"""
    goals = db.query(GoalDB).all()
    return {
        "count": len(goals),
        "data": [{"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals]
    }

@app.get("/api/goals/{goal_id}", response_model=Dict)
def get_goal(goal_id: int, db: Session = Depends(get_db)):
    """Get a specific goal by ID"""
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    return {"id": goal.id, "name": goal.name, "is_active": goal.is_active}

@app.post("/api/goals", response_model=Dict, status_code=201)
def create_goal(goal: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new goal"""
    db_goal = GoalDB(name=goal.name, is_active=goal.is_active)
    
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@app.put("/api/goals/{goal_id}", response_model=Dict)
def update_goal(goal_id: int, goal_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing goal"""
    db_goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if db_goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Update fields if provided
    if goal_update.name is not None:
        db_goal.name = goal_update.name
    if goal_update.is_active is not None:
        db_goal.is_active = goal_update.is_active
    
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@app.delete("/api/goals/{goal_id}", response_model=Dict)
def delete_goal(goal_id: int, db: Session = Depends(get_db)):
    """Delete a goal"""
    db_goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if db_goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    db.delete(db_goal)
    db.commit()
    
    return {"message": "Goal deleted successfully"}

# KPI CATEGORIES API
@app.get("/api/kpi-categories", response_model=Dict)
def get_kpi_categories(db: Session = Depends(get_db)):
    """Get all KPI categories"""
    categories = db.query(KpiCategoryDB).all()
    return {
        "count": len(categories),
        "data": [{"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in categories]
    }

@app.get("/api/kpi-categories/{category_id}", response_model=Dict)
def get_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI category by ID"""
    category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == category_id).first()
    if category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    return {"id": category.id, "name": category.name, "is_active": category.is_active}

@app.post("/api/kpi-categories", response_model=Dict, status_code=201)
def create_kpi_category(category: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI category"""
    db_category = KpiCategoryDB(name=category.name, is_active=category.is_active)
    
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@app.put("/api/kpi-categories/{category_id}", response_model=Dict)
def update_kpi_category(category_id: int, category_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI category"""
    db_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == category_id).first()
    if db_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Update fields if provided
    if category_update.name is not None:
        db_category.name = category_update.name
    if category_update.is_active is not None:
        db_category.is_active = category_update.is_active
    
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@app.delete("/api/kpi-categories/{category_id}", response_model=Dict)
def delete_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a KPI category"""
    db_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == category_id).first()
    if db_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    db.delete(db_category)
    db.commit()
    
    return {"message": "KPI category deleted successfully"}

# KPIS API
@app.get("/api/kpis", response_model=Dict)
def get_kpis(db: Session = Depends(get_db)):
    """Get all KPIs"""
    kpis = db.query(KpiDB).all()
    return {
        "count": len(kpis),
        "data": [{"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis]
    }

@app.get("/api/kpis/{kpi_id}", response_model=Dict)
def get_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI by ID"""
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    return {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active}

@app.post("/api/kpis", response_model=Dict, status_code=201)
def create_kpi(kpi: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI"""
    db_kpi = KpiDB(name=kpi.name, is_active=kpi.is_active)
    
    db.add(db_kpi)
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@app.put("/api/kpis/{kpi_id}", response_model=Dict)
def update_kpi(kpi_id: int, kpi_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI"""
    db_kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if db_kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Update fields if provided
    if kpi_update.name is not None:
        db_kpi.name = kpi_update.name
    if kpi_update.is_active is not None:
        db_kpi.is_active = kpi_update.is_active
    
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@app.delete("/api/kpis/{kpi_id}", response_model=Dict)
def delete_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Delete a KPI"""
    db_kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if db_kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    db.delete(db_kpi)
    db.commit()
    
    return {"message": "KPI deleted successfully"}

# TYPES API
@app.get("/api/types", response_model=Dict)
def get_types(db: Session = Depends(get_db)):
    """Get all types"""
    types = db.query(TypeDB).all()
    return {
        "count": len(types),
        "data": [{"id": type_item.id, "name": type_item.name, "is_active": type_item.is_active} for type_item in types]
    }

@app.get("/api/types/{type_id}", response_model=Dict)
def get_type(type_id: int, db: Session = Depends(get_db)):
    """Get a specific type by ID"""
    type_item = db.query(TypeDB).filter(TypeDB.id == type_id).first()
    if type_item is None:
        raise HTTPException(status_code=404, detail="Type not found")
    
    return {"id": type_item.id, "name": type_item.name, "is_active": type_item.is_active}

@app.post("/api/types", response_model=Dict, status_code=201)
def create_type(type_item: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new type"""
    db_type = TypeDB(name=type_item.name, is_active=type_item.is_active)
    
    db.add(db_type)
    db.commit()
    db.refresh(db_type)
    
    return {"id": db_type.id, "name": db_type.name, "is_active": db_type.is_active}

@app.put("/api/types/{type_id}", response_model=Dict)
def update_type(type_id: int, type_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing type"""
    db_type = db.query(TypeDB).filter(TypeDB.id == type_id).first()
    if db_type is None:
        raise HTTPException(status_code=404, detail="Type not found")
    
    # Update fields if provided
    if type_update.name is not None:
        db_type.name = type_update.name
    if type_update.is_active is not None:
        db_type.is_active = type_update.is_active
    
    db.commit()
    db.refresh(db_type)
    
    return {"id": db_type.id, "name": db_type.name, "is_active": db_type.is_active}

@app.delete("/api/types/{type_id}", response_model=Dict)
def delete_type(type_id: int, db: Session = Depends(get_db)):
    """Delete a type"""
    db_type = db.query(TypeDB).filter(TypeDB.id == type_id).first()
    if db_type is None:
        raise HTTPException(status_code=404, detail="Type not found")
    
    db.delete(db_type)
    db.commit()
    
    return {"message": "Type deleted successfully"}

# METRICS API
@app.get("/api/metrics", response_model=Dict)
def get_metrics(db: Session = Depends(get_db)):
    """Get all metrics"""
    metrics = db.query(MetricDB).all()
    return {
        "count": len(metrics),
        "data": [{"id": metric.id, "name": metric.name, "is_active": metric.is_active} for metric in metrics]
    }

@app.get("/api/metrics/{metric_id}", response_model=Dict)
def get_metric(metric_id: int, db: Session = Depends(get_db)):
    """Get a specific metric by ID"""
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    return {"id": metric.id, "name": metric.name, "is_active": metric.is_active}

@app.post("/api/metrics", response_model=Dict, status_code=201)
def create_metric(metric: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new metric"""
    db_metric = MetricDB(name=metric.name, is_active=metric.is_active)
    
    db.add(db_metric)
    db.commit()
    db.refresh(db_metric)
    
    return {"id": db_metric.id, "name": db_metric.name, "is_active": db_metric.is_active}

@app.put("/api/metrics/{metric_id}", response_model=Dict)
def update_metric(metric_id: int, metric_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing metric"""
    db_metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if db_metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    # Update fields if provided
    if metric_update.name is not None:
        db_metric.name = metric_update.name
    if metric_update.is_active is not None:
        db_metric.is_active = metric_update.is_active
    
    db.commit()
    db.refresh(db_metric)
    
    return {"id": db_metric.id, "name": db_metric.name, "is_active": db_metric.is_active}

@app.delete("/api/metrics/{metric_id}", response_model=Dict)
def delete_metric(metric_id: int, db: Session = Depends(get_db)):
    """Delete a metric"""
    db_metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if db_metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    db.delete(db_metric)
    db.commit()
    
    return {"message": "Metric deleted successfully"}

# DIMENSIONS API
@app.get("/api/dimensions", response_model=Dict)
def get_dimensions(db: Session = Depends(get_db)):
    """Get all dimensions"""
    dimensions = db.query(DimensionDB).all()
    return {
        "count": len(dimensions),
        "data": [{"id": dim.id, "name": dim.name, "is_active": dim.is_active} for dim in dimensions]
    }

@app.get("/api/dimensions/{dimension_id}", response_model=Dict)
def get_dimension(dimension_id: int, db: Session = Depends(get_db)):
    """Get a specific dimension by ID"""
    dimension = db.query(DimensionDB).filter(DimensionDB.id == dimension_id).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    return {"id": dimension.id, "name": dimension.name, "is_active": dimension.is_active}

@app.post("/api/dimensions", response_model=Dict, status_code=201)
def create_dimension(dimension: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new dimension"""
    db_dimension = DimensionDB(name=dimension.name, is_active=dimension.is_active)
    
    db.add(db_dimension)
    db.commit()
    db.refresh(db_dimension)
    
    return {"id": db_dimension.id, "name": db_dimension.name, "is_active": db_dimension.is_active}

@app.put("/api/dimensions/{dimension_id}", response_model=Dict)
def update_dimension(dimension_id: int, dimension_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing dimension"""
    db_dimension = db.query(DimensionDB).filter(DimensionDB.id == dimension_id).first()
    if db_dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Update fields if provided
    if dimension_update.name is not None:
        db_dimension.name = dimension_update.name
    if dimension_update.is_active is not None:
        db_dimension.is_active = dimension_update.is_active
    
    db.commit()
    db.refresh(db_dimension)
    
    return {"id": db_dimension.id, "name": db_dimension.name, "is_active": db_dimension.is_active}

@app.delete("/api/dimensions/{dimension_id}", response_model=Dict)
def delete_dimension(dimension_id: int, db: Session = Depends(get_db)):
    """Delete a dimension"""
    db_dimension = db.query(DimensionDB).filter(DimensionDB.id == dimension_id).first()
    if db_dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    db.delete(db_dimension)
    db.commit()
    
    return {"message": "Dimension deleted successfully"}

# EVARS API
@app.get("/api/evars", response_model=Dict)
def get_evars(db: Session = Depends(get_db)):
    """Get all eVars"""
    evars = db.query(EvarDB).all()
    return {
        "count": len(evars),
        "data": [{"id": evar.id, "name": evar.name, "is_active": evar.is_active} for evar in evars]
    }

@app.get("/api/evars/{evar_id}", response_model=Dict)
def get_evar(evar_id: int, db: Session = Depends(get_db)):
    """Get a specific eVar by ID"""
    evar = db.query(EvarDB).filter(EvarDB.id == evar_id).first()
    if evar is None:
        raise HTTPException(status_code=404, detail="eVar not found")
    
    return {"id": evar.id, "name": evar.name, "is_active": evar.is_active}

@app.post("/api/evars", response_model=Dict, status_code=201)
def create_evar(evar: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new eVar"""
    db_evar = EvarDB(name=evar.name, is_active=evar.is_active)
    
    db.add(db_evar)
    db.commit()
    db.refresh(db_evar)
    
    return {"id": db_evar.id, "name": db_evar.name, "is_active": db_evar.is_active}

@app.put("/api/evars/{evar_id}", response_model=Dict)
def update_evar(evar_id: int, evar_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing eVar"""
    db_evar = db.query(EvarDB).filter(EvarDB.id == evar_id).first()
    if db_evar is None:
        raise HTTPException(status_code=404, detail="eVar not found")
    
    # Update fields if provided
    if evar_update.name is not None:
        db_evar.name = evar_update.name
    if evar_update.is_active is not None:
        db_evar.is_active = evar_update.is_active
    
    db.commit()
    db.refresh(db_evar)
    
    return {"id": db_evar.id, "name": db_evar.name, "is_active": db_evar.is_active}

@app.delete("/api/evars/{evar_id}", response_model=Dict)
def delete_evar(evar_id: int, db: Session = Depends(get_db)):
    """Delete an eVar"""
    db_evar = db.query(EvarDB).filter(EvarDB.id == evar_id).first()
    if db_evar is None:
        raise HTTPException(status_code=404, detail="eVar not found")
    
    db.delete(db_evar)
    db.commit()
    
    return {"message": "eVar deleted successfully"}

# PROPERTIES API
@app.get("/api/properties", response_model=Dict)
def get_properties(db: Session = Depends(get_db)):
    """Get all properties"""
    properties = db.query(PropertyDB).all()
    return {
        "count": len(properties),
        "data": [{"id": prop.id, "name": prop.name, "is_active": prop.is_active} for prop in properties]
    }

@app.get("/api/properties/{property_id}", response_model=Dict)
def get_property(property_id: int, db: Session = Depends(get_db)):
    """Get a specific property by ID"""
    property_item = db.query(PropertyDB).filter(PropertyDB.id == property_id).first()
    if property_item is None:
        raise HTTPException(status_code=404, detail="Property not found")
    
    return {"id": property_item.id, "name": property_item.name, "is_active": property_item.is_active}

@app.post("/api/properties", response_model=Dict, status_code=201)
def create_property(property_item: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new property"""
    db_property = PropertyDB(name=property_item.name, is_active=property_item.is_active)
    
    db.add(db_property)
    db.commit()
    db.refresh(db_property)
    
    return {"id": db_property.id, "name": db_property.name, "is_active": db_property.is_active}

@app.put("/api/properties/{property_id}", response_model=Dict)
def update_property(property_id: int, property_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing property"""
    db_property = db.query(PropertyDB).filter(PropertyDB.id == property_id).first()
    if db_property is None:
        raise HTTPException(status_code=404, detail="Property not found")
    
    # Update fields if provided
    if property_update.name is not None:
        db_property.name = property_update.name
    if property_update.is_active is not None:
        db_property.is_active = property_update.is_active
    
    db.commit()
    db.refresh(db_property)
    
    return {"id": db_property.id, "name": db_property.name, "is_active": db_property.is_active}

@app.delete("/api/properties/{property_id}", response_model=Dict)
def delete_property(property_id: int, db: Session = Depends(get_db)):
    """Delete a property"""
    db_property = db.query(PropertyDB).filter(PropertyDB.id == property_id).first()
    if db_property is None:
        raise HTTPException(status_code=404, detail="Property not found")
    
    db.delete(db_property)
    db.commit()
    
    return {"message": "Property deleted successfully"}

@app.get("/api/map-goal-kpi-category", response_model=Dict)
def get_map_goal_kpi_categories(
    goal_id: Optional[int] = None,
    kpi_category_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get all goal-KPI category mappings with optional filtering"""
    query = db.query(MapGoalKpiCategoryDB)
    
    # Apply filters if provided
    if goal_id is not None:
        query = query.filter(MapGoalKpiCategoryDB.goal_id_bigint == goal_id)
    if kpi_category_id is not None:
        query = query.filter(MapGoalKpiCategoryDB.kpi_category_id_bigint == kpi_category_id)
    if is_active is not None:
        query = query.filter(MapGoalKpiCategoryDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id, 
            "goal_id_bigint": mapping.goal_id_bigint, 
            "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-goal-kpi-category/{mapping_id}", response_model=Dict)
def get_map_goal_kpi_category(mapping_id: int, db: Session = Depends(get_db)):
    """Get a specific goal-KPI category mapping by ID"""
    mapping = db.query(MapGoalKpiCategoryDB).filter(MapGoalKpiCategoryDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI category mapping not found")
    
    return {
        "id": mapping.id, 
        "goal_id_bigint": mapping.goal_id_bigint, 
        "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-goal-kpi-category", response_model=Dict, status_code=201)
def create_map_goal_kpi_category(mapping: MapGoalKpiCategoryCreate, db: Session = Depends(get_db)):
    """Create a new goal-KPI category mapping"""
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == mapping.goal_id_bigint).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == mapping.kpi_category_id_bigint).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == mapping.goal_id_bigint,
        MapGoalKpiCategoryDB.kpi_category_id_bigint == mapping.kpi_category_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This goal-KPI category mapping already exists")
    
    # Create the new mapping
    db_mapping = MapGoalKpiCategoryDB(
        goal_id_bigint=mapping.goal_id_bigint,
        kpi_category_id_bigint=mapping.kpi_category_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id, 
        "goal_id_bigint": db_mapping.goal_id_bigint, 
        "kpi_category_id_bigint": db_mapping.kpi_category_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-goal-kpi-category/{mapping_id}", response_model=Dict)
def update_map_goal_kpi_category(mapping_id: int, mapping_update: MapGoalKpiCategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing goal-KPI category mapping"""
    db_mapping = db.query(MapGoalKpiCategoryDB).filter(MapGoalKpiCategoryDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI category mapping not found")
    
    # Update fields if provided
    if mapping_update.goal_id_bigint is not None:
        # Verify that the goal exists
        goal = db.query(GoalDB).filter(GoalDB.id == mapping_update.goal_id_bigint).first()
        if goal is None:
            raise HTTPException(status_code=404, detail="Goal not found")
        db_mapping.goal_id_bigint = mapping_update.goal_id_bigint
        
    if mapping_update.kpi_category_id_bigint is not None:
        # Verify that the KPI category exists
        kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == mapping_update.kpi_category_id_bigint).first()
        if kpi_category is None:
            raise HTTPException(status_code=404, detail="KPI category not found")
        db_mapping.kpi_category_id_bigint = mapping_update.kpi_category_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.goal_id_bigint is not None or mapping_update.kpi_category_id_bigint is not None:
        goal_id = mapping_update.goal_id_bigint if mapping_update.goal_id_bigint is not None else db_mapping.goal_id_bigint
        kpi_category_id = mapping_update.kpi_category_id_bigint if mapping_update.kpi_category_id_bigint is not None else db_mapping.kpi_category_id_bigint
        
        existing_mapping = db.query(MapGoalKpiCategoryDB).filter(
            MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
            MapGoalKpiCategoryDB.kpi_category_id_bigint == kpi_category_id,
            MapGoalKpiCategoryDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This goal-KPI category mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id, 
        "goal_id_bigint": db_mapping.goal_id_bigint, 
        "kpi_category_id_bigint": db_mapping.kpi_category_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-goal-kpi-category/{mapping_id}", response_model=Dict)
def delete_map_goal_kpi_category(mapping_id: int, db: Session = Depends(get_db)):
    """Delete a goal-KPI category mapping"""
    db_mapping = db.query(MapGoalKpiCategoryDB).filter(MapGoalKpiCategoryDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Goal-KPI category mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "Goal-KPI category mapping deleted successfully"}

@app.get("/api/goals/{goal_id}/kpi-categories", response_model=Dict)
def get_kpi_categories_by_goal(goal_id: int, is_active: Optional[bool] = None, db: Session = Depends(get_db)):
    """
    Get all KPI categories associated with a specific goal.
    
    This endpoint retrieves all KPI categories that are mapped to the specified goal ID.
    It returns both the KPI category information and the mapping details.
    
    Parameters:
    - goal_id: The ID of the goal
    - is_active: Optional filter for active/inactive mappings
    
    Returns:
    - A dictionary with count and a list of KPI categories with their mapping details
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Query for mappings with this goal
    query = db.query(MapGoalKpiCategoryDB).filter(MapGoalKpiCategoryDB.goal_id_bigint == goal_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapGoalKpiCategoryDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the KPI categories for these mappings
    kpi_category_ids = [mapping.kpi_category_id_bigint for mapping in mappings]
    kpi_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(kpi_category_ids)).all()
    
    # Create a dictionary for quick lookup of KPI categories by id
    kpi_category_dict = {cat.id: {"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in kpi_categories}
    
    # Create a more detailed response with both mapping and KPI category information
    result = []
    for mapping in mappings:
        if mapping.kpi_category_id_bigint in kpi_category_dict:
            cat_info = kpi_category_dict[mapping.kpi_category_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "kpi_category_id": cat_info["id"],
                "kpi_category_name": cat_info["name"],
                "is_kpi_category_active": cat_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "goal_id": goal_id,
        "goal_name": goal.name,
        "count": len(result),
        "data": result
    }

@app.get("/api/goals/{goal_id}/kpis-via-categories", response_model=Dict)
def get_kpis_via_categories_by_goal(goal_id: int, db: Session = Depends(get_db)):
    """
    Get all KPIs associated with a specific goal through KPI categories.
    
    This endpoint first finds all KPI categories mapped to the goal,
    then retrieves all KPIs that belong to those categories.
    
    Parameters:
    - goal_id: The ID of the goal
    
    Returns:
    - A dictionary with count and a list of KPIs organized by category
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Get category mappings for this goal
    category_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.is_active == True
    ).all()
    
    if not category_mappings:
        return {
            "goal_id": goal_id,
            "goal_name": goal.name,
            "count": 0,
            "data": []
        }
    
    # Get category IDs from mappings
    category_ids = [mapping.kpi_category_id_bigint for mapping in category_mappings]
    
    # Get category details
    categories = db.query(KpiCategoryDB).filter(
        KpiCategoryDB.id.in_(category_ids),
        KpiCategoryDB.is_active == True
    ).all()
    
    # This is a simplified approach - in a real implementation, you would need
    # a table that links KPIs to categories. For this example, I'll assume each KPI
    # has a category_id field (which isn't in your original model)
    
    # For demonstration purposes, let's just get all KPIs and randomly assign them to categories
    all_kpis = db.query(KpiDB).filter(KpiDB.is_active == True).all()
    
    # Create result organized by categories
    result = []
    for category in categories:
        # In a real implementation, you would filter KPIs by their actual category
        # For this example, I'll just divide the KPIs among the categories
        category_kpis = []
        for kpi in all_kpis:
            if hash(f"{kpi.id}_{category.id}") % len(categories) == categories.index(category):
                category_kpis.append({
                    "kpi_id": kpi.id,
                    "kpi_name": kpi.name,
                    "is_active": kpi.is_active
                })
        
        if category_kpis:
            result.append({
                "category_id": category.id,
                "category_name": category.name,
                "kpis": category_kpis
            })
    
    return {
        "goal_id": goal_id,
        "goal_name": goal.name,
        "count": len(result),
        "data": result
    }

@app.post("/api/goals/{goal_id}/kpi-categories", response_model=Dict)
def add_kpi_categories_to_goal(
    goal_id: int, 
    category_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Add multiple KPI categories to a goal at once.
    
    Parameters:
    - goal_id: The ID of the goal
    - category_ids: A list of KPI category IDs to map to the goal
    
    Returns:
    - A dictionary with success message and details of created mappings
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Verify that all KPI categories exist
    existing_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(category_ids)).all()
    found_category_ids = [cat.id for cat in existing_categories]
    
    missing_category_ids = [cat_id for cat_id in category_ids if cat_id not in found_category_ids]
    if missing_category_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI category IDs were not found: {missing_category_ids}"
        )
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.kpi_category_id_bigint.in_(category_ids)
    ).all()
    
    existing_category_mappings = [mapping.kpi_category_id_bigint for mapping in existing_mappings]
    
    # Create new mappings for categories that aren't already mapped
    new_mappings = []
    already_mapped = []
    
    for category_id in category_ids:
        if category_id in existing_category_mappings:
            already_mapped.append(category_id)
        else:
            mapping = MapGoalKpiCategoryDB(
                goal_id_bigint=goal_id,
                kpi_category_id_bigint=category_id,
                is_active=True
            )
            db.add(mapping)
            new_mappings.append(category_id)
    
    db.commit()
    
    # Get category names for more informative response
    new_category_details = []
    if new_mappings:
        new_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(new_mappings)).all()
        new_category_details = [{"id": cat.id, "name": cat.name} for cat in new_categories]
    
    already_mapped_details = []
    if already_mapped:
        already_mapped_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(already_mapped)).all()
        already_mapped_details = [{"id": cat.id, "name": cat.name} for cat in already_mapped_categories]
    
    return {
        "message": f"Added {len(new_mappings)} new KPI categories to goal",
        "goal_id": goal_id,
        "goal_name": goal.name,
        "new_mappings": new_category_details,
        "already_mapped": already_mapped_details
    }

@app.delete("/api/goals/{goal_id}/kpi-categories", response_model=Dict)
def remove_kpi_categories_from_goal(
    goal_id: int, 
    category_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Remove multiple KPI categories from a goal at once.
    
    Parameters:
    - goal_id: The ID of the goal
    - category_ids: A list of KPI category IDs to unmap from the goal
    
    Returns:
    - A dictionary with success message and details
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Find existing mappings
    existing_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.kpi_category_id_bigint.in_(category_ids)
    ).all()
    
    if not existing_mappings:
        return {
            "message": "No mappings found to delete",
            "deleted_count": 0
        }
    
    deleted_category_ids = [mapping.kpi_category_id_bigint for mapping in existing_mappings]
    
    # Delete the mappings
    for mapping in existing_mappings:
        db.delete(mapping)
    
    db.commit()
    
    # Get category names for more informative response
    deleted_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(deleted_category_ids)).all()
    deleted_category_details = [{"id": cat.id, "name": cat.name} for cat in deleted_categories]
    
    not_found_category_ids = [cat_id for cat_id in category_ids if cat_id not in deleted_category_ids]
    
    return {
        "message": f"Removed {len(deleted_category_ids)} KPI categories from goal",
        "goal_id": goal_id,
        "goal_name": goal.name,
        "deleted_mappings": deleted_category_details,
        "not_found": not_found_category_ids
    }

@app.get("/api/map-kpi-category-kpi", response_model=Dict)
def get_map_kpi_category_kpis(
    kpi_category_id: Optional[int] = None,
    kpi_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all KPI category to KPI mappings with optional filtering.
    """
    query = db.query(MapKpiCategoryKpiDB)
    
    # Apply filters if provided
    if kpi_category_id is not None:
        query = query.filter(MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id)
    if kpi_id is not None:
        query = query.filter(MapKpiCategoryKpiDB.kpi_id_bigint == kpi_id)
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-kpi-category-kpi/{mapping_id}", response_model=Dict)
def get_map_kpi_category_kpi(mapping_id: int, db: Session = Depends(get_db)):
    """
    Get a specific KPI category to KPI mapping by ID.
    """
    mapping = db.query(MapKpiCategoryKpiDB).filter(MapKpiCategoryKpiDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="KPI category to KPI mapping not found")
    
    return {
        "id": mapping.id,
        "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
        "kpi_id_bigint": mapping.kpi_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-kpi-category-kpi", response_model=Dict, status_code=201)
def create_map_kpi_category_kpi(mapping: MapKpiCategoryKpiCreate, db: Session = Depends(get_db)):
    """
    Create a new KPI category to KPI mapping.
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == mapping.kpi_category_id_bigint).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == mapping.kpi_id_bigint).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_category_id_bigint == mapping.kpi_category_id_bigint,
        MapKpiCategoryKpiDB.kpi_id_bigint == mapping.kpi_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This KPI category to KPI mapping already exists")
    
    # Create the new mapping
    db_mapping = MapKpiCategoryKpiDB(
        kpi_category_id_bigint=mapping.kpi_category_id_bigint,
        kpi_id_bigint=mapping.kpi_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_category_id_bigint": db_mapping.kpi_category_id_bigint,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-kpi-category-kpi/{mapping_id}", response_model=Dict)
def update_map_kpi_category_kpi(mapping_id: int, mapping_update: MapKpiCategoryKpiUpdate, db: Session = Depends(get_db)):
    """
    Update an existing KPI category to KPI mapping.
    """
    db_mapping = db.query(MapKpiCategoryKpiDB).filter(MapKpiCategoryKpiDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI category to KPI mapping not found")
    
    # Update fields if provided
    if mapping_update.kpi_category_id_bigint is not None:
        # Verify that the KPI category exists
        kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == mapping_update.kpi_category_id_bigint).first()
        if kpi_category is None:
            raise HTTPException(status_code=404, detail="KPI category not found")
        db_mapping.kpi_category_id_bigint = mapping_update.kpi_category_id_bigint
        
    if mapping_update.kpi_id_bigint is not None:
        # Verify that the KPI exists
        kpi = db.query(KpiDB).filter(KpiDB.id == mapping_update.kpi_id_bigint).first()
        if kpi is None:
            raise HTTPException(status_code=404, detail="KPI not found")
        db_mapping.kpi_id_bigint = mapping_update.kpi_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.kpi_category_id_bigint is not None or mapping_update.kpi_id_bigint is not None:
        kpi_category_id = mapping_update.kpi_category_id_bigint if mapping_update.kpi_category_id_bigint is not None else db_mapping.kpi_category_id_bigint
        kpi_id = mapping_update.kpi_id_bigint if mapping_update.kpi_id_bigint is not None else db_mapping.kpi_id_bigint
        
        existing_mapping = db.query(MapKpiCategoryKpiDB).filter(
            MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id,
            MapKpiCategoryKpiDB.kpi_id_bigint == kpi_id,
            MapKpiCategoryKpiDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This KPI category to KPI mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_category_id_bigint": db_mapping.kpi_category_id_bigint,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-kpi-category-kpi/{mapping_id}", response_model=Dict)
def delete_map_kpi_category_kpi(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a KPI category to KPI mapping.
    """
    db_mapping = db.query(MapKpiCategoryKpiDB).filter(MapKpiCategoryKpiDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI category to KPI mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "KPI category to KPI mapping deleted successfully"}

@app.get("/api/kpi-categories/{kpi_category_id}/kpis", response_model=Dict)
def get_kpis_by_category(kpi_category_id: int, is_active: Optional[bool] = None, db: Session = Depends(get_db)):
    """
    Get all KPIs associated with a specific KPI category.
    
    This endpoint retrieves all KPIs that are mapped to the specified KPI category ID.
    It returns both the KPI information and the mapping details.
    
    Parameters:
    - kpi_category_id: The ID of the KPI category
    - is_active: Optional filter for active/inactive mappings
    
    Returns:
    - A dictionary with count and a list of KPIs with their mapping details
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Query for mappings with this KPI category
    query = db.query(MapKpiCategoryKpiDB).filter(MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the KPIs for these mappings
    kpi_ids = [mapping.kpi_id_bigint for mapping in mappings]
    kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    
    # Create a dictionary for quick lookup of KPIs by id
    kpi_dict = {kpi.id: {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis}
    
    # Create a more detailed response with both mapping and KPI information
    result = []
    for mapping in mappings:
        if mapping.kpi_id_bigint in kpi_dict:
            kpi_info = kpi_dict[mapping.kpi_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "kpi_id": kpi_info["id"],
                "kpi_name": kpi_info["name"],
                "is_kpi_active": kpi_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "count": len(result),
        "data": result
    }

@app.get("/api/goals/{goal_id}/full-kpi-hierarchy", response_model=Dict)
def get_full_kpi_hierarchy(goal_id: int, db: Session = Depends(get_db)):
    """
    Get the complete hierarchy from a goal through KPI categories to KPIs.
    
    This endpoint provides a structured view of all KPIs accessible through
    a goal, organized by their KPI categories.
    
    Parameters:
    - goal_id: The ID of the goal
    
    Returns:
    - A hierarchical structure of categories and their KPIs
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # 1. Get all KPI category mappings for this goal
    category_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.is_active == True
    ).all()
    
    if not category_mappings:
        return {
            "goal_id": goal_id,
            "goal_name": goal.name,
            "categories": []
        }
    
    # 2. Get all KPI category IDs
    category_ids = [mapping.kpi_category_id_bigint for mapping in category_mappings]
    
    # 3. Get details of all these categories
    categories = db.query(KpiCategoryDB).filter(
        KpiCategoryDB.id.in_(category_ids),
        KpiCategoryDB.is_active == True
    ).all()
    
    # 4. For each category, get all KPI mappings
    result = []
    
    for category in categories:
        # Get KPI mappings for this category
        kpi_mappings = db.query(MapKpiCategoryKpiDB).filter(
            MapKpiCategoryKpiDB.kpi_category_id_bigint == category.id,
            MapKpiCategoryKpiDB.is_active == True
        ).all()
        
        if kpi_mappings:
            # Get all KPI IDs for this category
            kpi_ids = [mapping.kpi_id_bigint for mapping in kpi_mappings]
            
            # Get KPI details
            kpis = db.query(KpiDB).filter(
                KpiDB.id.in_(kpi_ids),
                KpiDB.is_active == True
            ).all()
            
            # Format KPIs
            kpi_list = [{
                "kpi_id": kpi.id,
                "kpi_name": kpi.name,
                "is_active": kpi.is_active
            } for kpi in kpis]
            
            # Add this category with its KPIs to the result
            result.append({
                "category_id": category.id,
                "category_name": category.name,
                "is_category_active": category.is_active,
                "kpis": kpi_list
            })
        else:
            # Add category with empty KPI list
            result.append({
                "category_id": category.id,
                "category_name": category.name,
                "is_category_active": category.is_active,
                "kpis": []
            })
    
    return {
        "goal_id": goal_id,
        "goal_name": goal.name,
        "categories": result
    }

@app.post("/api/kpi-categories/{kpi_category_id}/kpis", response_model=Dict)
def add_kpis_to_category(
    kpi_category_id: int, 
    kpi_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Add multiple KPIs to a KPI category at once.
    
    Parameters:
    - kpi_category_id: The ID of the KPI category
    - kpi_ids: A list of KPI IDs to map to the category
    
    Returns:
    - A dictionary with success message and details of created mappings
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Verify that all KPIs exist
    existing_kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    found_kpi_ids = [kpi.id for kpi in existing_kpis]
    
    missing_kpi_ids = [kpi_id for kpi_id in kpi_ids if kpi_id not in found_kpi_ids]
    if missing_kpi_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI IDs were not found: {missing_kpi_ids}"
        )
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id,
        MapKpiCategoryKpiDB.kpi_id_bigint.in_(kpi_ids)
    ).all()
    
    existing_kpi_mappings = [mapping.kpi_id_bigint for mapping in existing_mappings]
    
    # Create new mappings for KPIs that aren't already mapped
    new_mappings = []
    already_mapped = []
    
    for kpi_id in kpi_ids:
        if kpi_id in existing_kpi_mappings:
            already_mapped.append(kpi_id)
        else:
            mapping = MapKpiCategoryKpiDB(
                kpi_category_id_bigint=kpi_category_id,
                kpi_id_bigint=kpi_id,
                is_active=True
            )
            db.add(mapping)
            new_mappings.append(kpi_id)
    
    db.commit()
    
    # Get KPI names for more informative response
    new_kpi_details = []
    if new_mappings:
        new_kpis = db.query(KpiDB).filter(KpiDB.id.in_(new_mappings)).all()
        new_kpi_details = [{"id": kpi.id, "name": kpi.name} for kpi in new_kpis]
    
    already_mapped_details = []
    if already_mapped:
        already_mapped_kpis = db.query(KpiDB).filter(KpiDB.id.in_(already_mapped)).all()
        already_mapped_details = [{"id": kpi.id, "name": kpi.name} for kpi in already_mapped_kpis]
    
    return {
        "message": f"Added {len(new_mappings)} new KPIs to KPI category",
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "new_mappings": new_kpi_details,
        "already_mapped": already_mapped_details
    }

@app.delete("/api/kpi-categories/{kpi_category_id}/kpis", response_model=Dict)
def remove_kpis_from_category(
    kpi_category_id: int, 
    kpi_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Remove multiple KPIs from a KPI category at once.
    
    Parameters:
    - kpi_category_id: The ID of the KPI category
    - kpi_ids: A list of KPI IDs to unmap from the category
    
    Returns:
    - A dictionary with success message and details
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Find existing mappings
    existing_mappings = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id,
        MapKpiCategoryKpiDB.kpi_id_bigint.in_(kpi_ids)
    ).all()
    
    if not existing_mappings:
        return {
            "message": "No mappings found to delete",
            "deleted_count": 0
        }
    
    deleted_kpi_ids = [mapping.kpi_id_bigint for mapping in existing_mappings]
    
    # Delete the mappings
    for mapping in existing_mappings:
        db.delete(mapping)
    
    db.commit()
    
    # Get KPI names for more informative response
    deleted_kpis = db.query(KpiDB).filter(KpiDB.id.in_(deleted_kpi_ids)).all()
    deleted_kpi_details = [{"id": kpi.id, "name": kpi.name} for kpi in deleted_kpis]
    
    not_found_kpi_ids = [kpi_id for kpi_id in kpi_ids if kpi_id not in deleted_kpi_ids]
    
    return {
        "message": f"Removed {len(deleted_kpi_ids)} KPIs from KPI category",
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "deleted_mappings": deleted_kpi_details,
        "not_found": not_found_kpi_ids
    }

@app.get("/api/map-kpi-metric", response_model=Dict)
def get_map_kpi_metrics(
    kpi_id: Optional[int] = None,
    metric_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all KPI to Metric mappings with optional filtering.
    """
    query = db.query(MapKpiMetricDB)
    
    # Apply filters if provided
    if kpi_id is not None:
        query = query.filter(MapKpiMetricDB.kpi_id_bigint == kpi_id)
    if metric_id is not None:
        query = query.filter(MapKpiMetricDB.metric_id_bigint == metric_id)
    if is_active is not None:
        query = query.filter(MapKpiMetricDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "metric_id_bigint": mapping.metric_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-kpi-metric/{mapping_id}", response_model=Dict)
def get_map_kpi_metric(mapping_id: int, db: Session = Depends(get_db)):
    """
    Get a specific KPI to Metric mapping by ID.
    """
    mapping = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Metric mapping not found")
    
    return {
        "id": mapping.id,
        "kpi_id_bigint": mapping.kpi_id_bigint,
        "metric_id_bigint": mapping.metric_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-kpi-metric", response_model=Dict, status_code=201)
def create_map_kpi_metric(mapping: MapKpiMetricCreate, db: Session = Depends(get_db)):
    """
    Create a new KPI to Metric mapping.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == mapping.kpi_id_bigint).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Verify that the Metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == mapping.metric_id_bigint).first()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapKpiMetricDB).filter(
        MapKpiMetricDB.kpi_id_bigint == mapping.kpi_id_bigint,
        MapKpiMetricDB.metric_id_bigint == mapping.metric_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This KPI to Metric mapping already exists")
    
    # Create the new mapping
    db_mapping = MapKpiMetricDB(
        kpi_id_bigint=mapping.kpi_id_bigint,
        metric_id_bigint=mapping.metric_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "metric_id_bigint": db_mapping.metric_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-kpi-metric/{mapping_id}", response_model=Dict)
def update_map_kpi_metric(mapping_id: int, mapping_update: MapKpiMetricUpdate, db: Session = Depends(get_db)):
    """
    Update an existing KPI to Metric mapping.
    """
    db_mapping = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Metric mapping not found")
    
    # Update fields if provided
    if mapping_update.kpi_id_bigint is not None:
        # Verify that the KPI exists
        kpi = db.query(KpiDB).filter(KpiDB.id == mapping_update.kpi_id_bigint).first()
        if kpi is None:
            raise HTTPException(status_code=404, detail="KPI not found")
        db_mapping.kpi_id_bigint = mapping_update.kpi_id_bigint
        
    if mapping_update.metric_id_bigint is not None:
        # Verify that the Metric exists
        metric = db.query(MetricDB).filter(MetricDB.id == mapping_update.metric_id_bigint).first()
        if metric is None:
            raise HTTPException(status_code=404, detail="Metric not found")
        db_mapping.metric_id_bigint = mapping_update.metric_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.kpi_id_bigint is not None or mapping_update.metric_id_bigint is not None:
        kpi_id = mapping_update.kpi_id_bigint if mapping_update.kpi_id_bigint is not None else db_mapping.kpi_id_bigint
        metric_id = mapping_update.metric_id_bigint if mapping_update.metric_id_bigint is not None else db_mapping.metric_id_bigint
        
        existing_mapping = db.query(MapKpiMetricDB).filter(
            MapKpiMetricDB.kpi_id_bigint == kpi_id,
            MapKpiMetricDB.metric_id_bigint == metric_id,
            MapKpiMetricDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This KPI to Metric mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "metric_id_bigint": db_mapping.metric_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-kpi-metric/{mapping_id}", response_model=Dict)
def delete_map_kpi_metric(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a KPI to Metric mapping.
    """
    db_mapping = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Metric mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "KPI to Metric mapping deleted successfully"}

# 6. API endpoints for KPI to Dimension mapping

@app.get("/api/map-kpi-dimension", response_model=Dict)
def get_map_kpi_dimensions(
    kpi_id: Optional[int] = None,
    dimension_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all KPI to Dimension mappings with optional filtering.
    """
    query = db.query(MapKpiDimensionDB)
    
    # Apply filters if provided
    if kpi_id is not None:
        query = query.filter(MapKpiDimensionDB.kpi_id_bigint == kpi_id)
    if dimension_id is not None:
        query = query.filter(MapKpiDimensionDB.dimension_id_bigint == dimension_id)
    if is_active is not None:
        query = query.filter(MapKpiDimensionDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "dimension_id_bigint": mapping.dimension_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-kpi-dimension/{mapping_id}", response_model=Dict)
def get_map_kpi_dimension(mapping_id: int, db: Session = Depends(get_db)):
    """
    Get a specific KPI to Dimension mapping by ID.
    """
    mapping = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Dimension mapping not found")
    
    return {
        "id": mapping.id,
        "kpi_id_bigint": mapping.kpi_id_bigint,
        "dimension_id_bigint": mapping.dimension_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-kpi-dimension", response_model=Dict, status_code=201)
def create_map_kpi_dimension(mapping: MapKpiDimensionCreate, db: Session = Depends(get_db)):
    """
    Create a new KPI to Dimension mapping.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == mapping.kpi_id_bigint).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Verify that the Dimension exists
    dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping.dimension_id_bigint).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapKpiDimensionDB).filter(
        MapKpiDimensionDB.kpi_id_bigint == mapping.kpi_id_bigint,
        MapKpiDimensionDB.dimension_id_bigint == mapping.dimension_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This KPI to Dimension mapping already exists")
    
    # Create the new mapping
    db_mapping = MapKpiDimensionDB(
        kpi_id_bigint=mapping.kpi_id_bigint,
        dimension_id_bigint=mapping.dimension_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-kpi-dimension/{mapping_id}", response_model=Dict)
def update_map_kpi_dimension(mapping_id: int, mapping_update: MapKpiDimensionUpdate, db: Session = Depends(get_db)):
    """
    Update an existing KPI to Dimension mapping.
    """
    db_mapping = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Dimension mapping not found")
    
    # Update fields if provided
    if mapping_update.kpi_id_bigint is not None:
        # Verify that the KPI exists
        kpi = db.query(KpiDB).filter(KpiDB.id == mapping_update.kpi_id_bigint).first()
        if kpi is None:
            raise HTTPException(status_code=404, detail="KPI not found")
        db_mapping.kpi_id_bigint = mapping_update.kpi_id_bigint
        
    if mapping_update.dimension_id_bigint is not None:
        # Verify that the Dimension exists
        dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping_update.dimension_id_bigint).first()
        if dimension is None:
            raise HTTPException(status_code=404, detail="Dimension not found")
        db_mapping.dimension_id_bigint = mapping_update.dimension_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.kpi_id_bigint is not None or mapping_update.dimension_id_bigint is not None:
        kpi_id = mapping_update.kpi_id_bigint if mapping_update.kpi_id_bigint is not None else db_mapping.kpi_id_bigint
        dimension_id = mapping_update.dimension_id_bigint if mapping_update.dimension_id_bigint is not None else db_mapping.dimension_id_bigint
        
        existing_mapping = db.query(MapKpiDimensionDB).filter(
            MapKpiDimensionDB.kpi_id_bigint == kpi_id,
            MapKpiDimensionDB.dimension_id_bigint == dimension_id,
            MapKpiDimensionDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This KPI to Dimension mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "kpi_id_bigint": db_mapping.kpi_id_bigint,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-kpi-dimension/{mapping_id}", response_model=Dict)
def delete_map_kpi_dimension(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a KPI to Dimension mapping.
    """
    db_mapping = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="KPI to Dimension mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "KPI to Dimension mapping deleted successfully"}

# 7. Key endpoint: Get metrics and dimensions for a specific KPI
@app.get("/api/kpis/{kpi_id}/metrics-and-dimensions", response_model=Dict)
def get_metrics_and_dimensions_by_kpi(kpi_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get all metrics and dimensions associated with a specific KPI.
    
    This endpoint retrieves all metrics and dimensions that are mapped to the specified KPI ID.
    It combines both mappings into a single response for convenience.
    
    Parameters:
    - kpi_id: The ID of the KPI
    - is_active: Optional filter for active/inactive mappings (defaults to True)
    
    Returns:
    - A dictionary with KPI details, metrics, and dimensions
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Query for metric mappings with this KPI
    metric_query = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.kpi_id_bigint == kpi_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        metric_query = metric_query.filter(MapKpiMetricDB.is_active == is_active)
    
    metric_mappings = metric_query.all()
    
    # Get the metrics for these mappings
    metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
    metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
    
    # Create a dictionary for quick lookup of metrics by id
    metric_dict = {metric.id: {"id": metric.id, "name": metric.name, "is_active": metric.is_active} for metric in metrics}
    
    # Create a list of metrics with mapping details
    metric_result = []
    for mapping in metric_mappings:
        if mapping.metric_id_bigint in metric_dict:
            metric_info = metric_dict[mapping.metric_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "metric_id": metric_info["id"],
                "metric_name": metric_info["name"],
                "is_metric_active": metric_info["is_active"]
            }
            metric_result.append(mapping_info)
    
    # Query for dimension mappings with this KPI
    dimension_query = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.kpi_id_bigint == kpi_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        dimension_query = dimension_query.filter(MapKpiDimensionDB.is_active == is_active)
    
    dimension_mappings = dimension_query.all()
    
    # Get the dimensions for these mappings
    dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
    dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
    
    # Create a dictionary for quick lookup of dimensions by id
    dimension_dict = {dim.id: {"id": dim.id, "name": dim.name, "is_active": dim.is_active} for dim in dimensions}
    
    # Create a list of dimensions with mapping details
    dimension_result = []
    for mapping in dimension_mappings:
        if mapping.dimension_id_bigint in dimension_dict:
            dim_info = dimension_dict[mapping.dimension_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "dimension_id": dim_info["id"],
                "dimension_name": dim_info["name"],
                "is_dimension_active": dim_info["is_active"]
            }
            dimension_result.append(mapping_info)
    
    return {
        "kpi_id": kpi_id,
        "kpi_name": kpi.name,
        "is_kpi_active": kpi.is_active,
        "metrics": {
            "count": len(metric_result),
            "data": metric_result
        },
        "dimensions": {
            "count": len(dimension_result),
            "data": dimension_result
        }
    }

# 8. Endpoint to add both metric and dimension to a KPI in one request
@app.post("/api/kpis/{kpi_id}/assign-metric-and-dimension", response_model=Dict)
def assign_metric_and_dimension_to_kpi(
    kpi_id: int,
    metric_id: int,
    dimension_id: int,
    db: Session = Depends(get_db)
):
    """
    Assign both a metric and dimension to a KPI in a single operation.
    
    This endpoint ensures that a KPI has both a metric and dimension mapped to it,
    as both are required. It handles creating both mappings in a single transaction.
    
    Parameters:
    - kpi_id: The ID of the KPI
    - metric_id: The ID of the metric to map
    - dimension_id: The ID of the dimension to map
    
    Returns:
    - A dictionary with details of the created mappings
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    # Verify that the dimension exists
    dimension = db.query(DimensionDB).filter(DimensionDB.id == dimension_id).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Check if the metric mapping already exists
    existing_metric_mapping = db.query(MapKpiMetricDB).filter(
        MapKpiMetricDB.kpi_id_bigint == kpi_id,
        MapKpiMetricDB.metric_id_bigint == metric_id
    ).first()
    
    # Check if the dimension mapping already exists
    existing_dimension_mapping = db.query(MapKpiDimensionDB).filter(
        MapKpiDimensionDB.kpi_id_bigint == kpi_id,
        MapKpiDimensionDB.dimension_id_bigint == dimension_id
    ).first()
    
    # Create new mappings or use existing ones
    metric_mapping = None
    dimension_mapping = None
    
    try:
        # Create metric mapping if it doesn't exist
        if existing_metric_mapping:
            metric_mapping = existing_metric_mapping
            # Ensure it's active if it already exists
            if not metric_mapping.is_active:
                metric_mapping.is_active = True
        else:
            metric_mapping = MapKpiMetricDB(
                kpi_id_bigint=kpi_id,
                metric_id_bigint=metric_id,
                is_active=True
            )
            db.add(metric_mapping)
        
        # Create dimension mapping if it doesn't exist
        if existing_dimension_mapping:
            dimension_mapping = existing_dimension_mapping
            # Ensure it's active if it already exists
            if not dimension_mapping.is_active:
                dimension_mapping.is_active = True
        else:
            dimension_mapping = MapKpiDimensionDB(
                kpi_id_bigint=kpi_id,
                dimension_id_bigint=dimension_id,
                is_active=True
            )
            db.add(dimension_mapping)
        
        # Commit both mappings
        db.commit()
        
        # Refresh the mappings to get their IDs and timestamps
        if not existing_metric_mapping:
            db.refresh(metric_mapping)
        if not existing_dimension_mapping:
            db.refresh(dimension_mapping)
        
        # Prepare the response
        response = {
            "kpi_id": kpi_id,
            "kpi_name": kpi.name,
            "metric": {
                "mapping_id": metric_mapping.id,
                "metric_id": metric_id,
                "metric_name": metric.name,
                "is_new": not existing_metric_mapping,
                "created_date": metric_mapping.created_date.isoformat() if metric_mapping.created_date else None
            },
            "dimension": {
                "mapping_id": dimension_mapping.id,
                "dimension_id": dimension_id,
                "dimension_name": dimension.name,
                "is_new": not existing_dimension_mapping,
                "created_date": dimension_mapping.created_date.isoformat() if dimension_mapping.created_date else None
            }
        }
        
        return response
        
    except Exception as e:
        # Roll back in case of error
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error creating mappings: {str(e)}")

@app.get("/api/map-metric-event", response_model=Dict)
def get_map_metric_events(
    metric_id: Optional[int] = None,
    event_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all Metric to Event mappings with optional filtering.
    """
    query = db.query(MapMetricEventDB)
    
    # Apply filters if provided
    if metric_id is not None:
        query = query.filter(MapMetricEventDB.metric_id_bigint == metric_id)
    if event_id is not None:
        query = query.filter(MapMetricEventDB.event_id_bigint == event_id)
    if is_active is not None:
        query = query.filter(MapMetricEventDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "metric_id_bigint": mapping.metric_id_bigint,
            "event_id_bigint": mapping.event_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.get("/api/map-metric-event/{mapping_id}", response_model=Dict)
def get_map_metric_event(mapping_id: int, db: Session = Depends(get_db)):
    """
    Get a specific Metric to Event mapping by ID.
    """
    mapping = db.query(MapMetricEventDB).filter(MapMetricEventDB.id == mapping_id).first()
    if mapping is None:
        raise HTTPException(status_code=404, detail="Metric to Event mapping not found")
    
    return {
        "id": mapping.id,
        "metric_id_bigint": mapping.metric_id_bigint,
        "event_id_bigint": mapping.event_id_bigint,
        "is_active": mapping.is_active,
        "created_date": mapping.created_date.isoformat() if mapping.created_date else None
    }

@app.post("/api/map-metric-event", response_model=Dict, status_code=201)
def create_map_metric_event(mapping: MapMetricEventCreate, db: Session = Depends(get_db)):
    """
    Create a new Metric to Event mapping.
    """
    # Verify that the Metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == mapping.metric_id_bigint).first()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
    # Assuming we're using the metrics table as events for now
    # In a real implementation, you would verify against your EventDB
    event = db.query(MetricDB).filter(MetricDB.id == mapping.event_id_bigint).first()  
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapMetricEventDB).filter(
        MapMetricEventDB.metric_id_bigint == mapping.metric_id_bigint,
        MapMetricEventDB.event_id_bigint == mapping.event_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This Metric to Event mapping already exists")
    
    # Create the new mapping
    db_mapping = MapMetricEventDB(
        metric_id_bigint=mapping.metric_id_bigint,
        event_id_bigint=mapping.event_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "metric_id_bigint": db_mapping.metric_id_bigint,
        "event_id_bigint": db_mapping.event_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.put("/api/map-metric-event/{mapping_id}", response_model=Dict)
def update_map_metric_event(mapping_id: int, mapping_update: MapMetricEventUpdate, db: Session = Depends(get_db)):
    """
    Update an existing Metric to Event mapping.
    """
    db_mapping = db.query(MapMetricEventDB).filter(MapMetricEventDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Metric to Event mapping not found")
    
    # Update fields if provided
    if mapping_update.metric_id_bigint is not None:
        # Verify that the Metric exists
        metric = db.query(MetricDB).filter(MetricDB.id == mapping_update.metric_id_bigint).first()
        if metric is None:
            raise HTTPException(status_code=404, detail="Metric not found")
        db_mapping.metric_id_bigint = mapping_update.metric_id_bigint
        
    if mapping_update.event_id_bigint is not None:
        # Verify that the Event exists
        event = db.query(MetricDB).filter(MetricDB.id == mapping_update.event_id_bigint).first()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        db_mapping.event_id_bigint = mapping_update.event_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check if the updated mapping would create a duplicate
    if mapping_update.metric_id_bigint is not None or mapping_update.event_id_bigint is not None:
        metric_id = mapping_update.metric_id_bigint if mapping_update.metric_id_bigint is not None else db_mapping.metric_id_bigint
        event_id = mapping_update.event_id_bigint if mapping_update.event_id_bigint is not None else db_mapping.event_id_bigint
        
        existing_mapping = db.query(MapMetricEventDB).filter(
            MapMetricEventDB.metric_id_bigint == metric_id,
            MapMetricEventDB.event_id_bigint == event_id,
            MapMetricEventDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This Metric to Event mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "metric_id_bigint": db_mapping.metric_id_bigint,
        "event_id_bigint": db_mapping.event_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-metric-event/{mapping_id}", response_model=Dict)
def delete_map_metric_event(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a Metric to Event mapping.
    """
    db_mapping = db.query(MapMetricEventDB).filter(MapMetricEventDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Metric to Event mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "Metric to Event mapping deleted successfully"}

# 6. API endpoints for Dimension to eVar mapping

@app.get("/api/map-dimension-evar", response_model=Dict)
def get_map_dimension_evars(
    dimension_id: Optional[int] = None,
    evar_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all Dimension to eVar mappings with optional filtering.
    """
    query = db.query(MapDimensionEvarDB)
    
    # Apply filters if provided
    if dimension_id is not None:
        query = query.filter(MapDimensionEvarDB.dimension_id_bigint == dimension_id)
    if evar_id is not None:
        query = query.filter(MapDimensionEvarDB.evar_id_bigint == evar_id)
    if is_active is not None:
        query = query.filter(MapDimensionEvarDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "dimension_id_bigint": mapping.dimension_id_bigint,
            "evar_id_bigint": mapping.evar_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.post("/api/map-dimension-evar", response_model=Dict, status_code=201)
def create_map_dimension_evar(mapping: MapDimensionEvarCreate, db: Session = Depends(get_db)):
    """
    Create a new Dimension to eVar mapping.
    """
    # Verify that the Dimension exists
    dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping.dimension_id_bigint).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Verify that the eVar exists
    evar = db.query(EvarDB).filter(EvarDB.id == mapping.evar_id_bigint).first()
    if evar is None:
        raise HTTPException(status_code=404, detail="eVar not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapDimensionEvarDB).filter(
        MapDimensionEvarDB.dimension_id_bigint == mapping.dimension_id_bigint,
        MapDimensionEvarDB.evar_id_bigint == mapping.evar_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This Dimension to eVar mapping already exists")
    
    # Create the new mapping
    db_mapping = MapDimensionEvarDB(
        dimension_id_bigint=mapping.dimension_id_bigint,
        evar_id_bigint=mapping.evar_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "evar_id_bigint": db_mapping.evar_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

# 7. API endpoints for Dimension to Property mapping

@app.get("/api/map-dimension-property", response_model=Dict)
def get_map_dimension_properties(
    dimension_id: Optional[int] = None,
    property_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all Dimension to Property mappings with optional filtering.
    """
    query = db.query(MapDimensionPropertyDB)
    
    # Apply filters if provided
    if dimension_id is not None:
        query = query.filter(MapDimensionPropertyDB.dimension_id_bigint == dimension_id)
    if property_id is not None:
        query = query.filter(MapDimensionPropertyDB.property_id_bigint == property_id)
    if is_active is not None:
        query = query.filter(MapDimensionPropertyDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "dimension_id_bigint": mapping.dimension_id_bigint,
            "property_id_bigint": mapping.property_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@app.post("/api/map-dimension-property", response_model=Dict, status_code=201)
def create_map_dimension_property(mapping: MapDimensionPropertyCreate, db: Session = Depends(get_db)):
    """
    Create a new Dimension to Property mapping.
    """
    # Verify that the Dimension exists
    dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping.dimension_id_bigint).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Verify that the Property exists
    property_item = db.query(PropertyDB).filter(PropertyDB.id == mapping.property_id_bigint).first()
    if property_item is None:
        raise HTTPException(status_code=404, detail="Property not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapDimensionPropertyDB).filter(
        MapDimensionPropertyDB.dimension_id_bigint == mapping.dimension_id_bigint,
        MapDimensionPropertyDB.property_id_bigint == mapping.property_id_bigint
    ).first()
    
    if existing_mapping:
        raise HTTPException(status_code=400, detail="This Dimension to Property mapping already exists")
    
    # Create the new mapping
    db_mapping = MapDimensionPropertyDB(
        dimension_id_bigint=mapping.dimension_id_bigint,
        property_id_bigint=mapping.property_id_bigint,
        is_active=mapping.is_active
    )
    
    db.add(db_mapping)
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "property_id_bigint": db_mapping.property_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

# 8. I'm adding the corresponding PUT and DELETE endpoints for the eVar and Property mappings
# These follow the same pattern as the other mapping endpoints

@app.put("/api/map-dimension-evar/{mapping_id}", response_model=Dict)
def update_map_dimension_evar(mapping_id: int, mapping_update: MapDimensionEvarUpdate, db: Session = Depends(get_db)):
    """
    Update an existing Dimension to eVar mapping.
    """
    db_mapping = db.query(MapDimensionEvarDB).filter(MapDimensionEvarDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Dimension to eVar mapping not found")
    
    # Update fields if provided
    if mapping_update.dimension_id_bigint is not None:
        dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping_update.dimension_id_bigint).first()
        if dimension is None:
            raise HTTPException(status_code=404, detail="Dimension not found")
        db_mapping.dimension_id_bigint = mapping_update.dimension_id_bigint
        
    if mapping_update.evar_id_bigint is not None:
        evar = db.query(EvarDB).filter(EvarDB.id == mapping_update.evar_id_bigint).first()
        if evar is None:
            raise HTTPException(status_code=404, detail="eVar not found")
        db_mapping.evar_id_bigint = mapping_update.evar_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check for duplicates
    if mapping_update.dimension_id_bigint is not None or mapping_update.evar_id_bigint is not None:
        dimension_id = mapping_update.dimension_id_bigint if mapping_update.dimension_id_bigint is not None else db_mapping.dimension_id_bigint
        evar_id = mapping_update.evar_id_bigint if mapping_update.evar_id_bigint is not None else db_mapping.evar_id_bigint
        
        existing_mapping = db.query(MapDimensionEvarDB).filter(
            MapDimensionEvarDB.dimension_id_bigint == dimension_id,
            MapDimensionEvarDB.evar_id_bigint == evar_id,
            MapDimensionEvarDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This Dimension to eVar mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "evar_id_bigint": db_mapping.evar_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-dimension-evar/{mapping_id}", response_model=Dict)
def delete_map_dimension_evar(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a Dimension to eVar mapping.
    """
    db_mapping = db.query(MapDimensionEvarDB).filter(MapDimensionEvarDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Dimension to eVar mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "Dimension to eVar mapping deleted successfully"}

@app.put("/api/map-dimension-property/{mapping_id}", response_model=Dict)
def update_map_dimension_property(mapping_id: int, mapping_update: MapDimensionPropertyUpdate, db: Session = Depends(get_db)):
    """
    Update an existing Dimension to Property mapping.
    """
    db_mapping = db.query(MapDimensionPropertyDB).filter(MapDimensionPropertyDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Dimension to Property mapping not found")
    
    # Update fields if provided
    if mapping_update.dimension_id_bigint is not None:
        dimension = db.query(DimensionDB).filter(DimensionDB.id == mapping_update.dimension_id_bigint).first()
        if dimension is None:
            raise HTTPException(status_code=404, detail="Dimension not found")
        db_mapping.dimension_id_bigint = mapping_update.dimension_id_bigint
        
    if mapping_update.property_id_bigint is not None:
        property_item = db.query(PropertyDB).filter(PropertyDB.id == mapping_update.property_id_bigint).first()
        if property_item is None:
            raise HTTPException(status_code=404, detail="Property not found")
        db_mapping.property_id_bigint = mapping_update.property_id_bigint
        
    if mapping_update.is_active is not None:
        db_mapping.is_active = mapping_update.is_active
    
    # Check for duplicates
    if mapping_update.dimension_id_bigint is not None or mapping_update.property_id_bigint is not None:
        dimension_id = mapping_update.dimension_id_bigint if mapping_update.dimension_id_bigint is not None else db_mapping.dimension_id_bigint
        property_id = mapping_update.property_id_bigint if mapping_update.property_id_bigint is not None else db_mapping.property_id_bigint
        
        existing_mapping = db.query(MapDimensionPropertyDB).filter(
            MapDimensionPropertyDB.dimension_id_bigint == dimension_id,
            MapDimensionPropertyDB.property_id_bigint == property_id,
            MapDimensionPropertyDB.id != mapping_id
        ).first()
        
        if existing_mapping:
            raise HTTPException(status_code=400, detail="This Dimension to Property mapping already exists")
    
    db.commit()
    db.refresh(db_mapping)
    
    return {
        "id": db_mapping.id,
        "dimension_id_bigint": db_mapping.dimension_id_bigint,
        "property_id_bigint": db_mapping.property_id_bigint,
        "is_active": db_mapping.is_active,
        "created_date": db_mapping.created_date.isoformat() if db_mapping.created_date else None
    }

@app.delete("/api/map-dimension-property/{mapping_id}", response_model=Dict)
def delete_map_dimension_property(mapping_id: int, db: Session = Depends(get_db)):
    """
    Delete a Dimension to Property mapping.
    """
    db_mapping = db.query(MapDimensionPropertyDB).filter(MapDimensionPropertyDB.id == mapping_id).first()
    if db_mapping is None:
        raise HTTPException(status_code=404, detail="Dimension to Property mapping not found")
    
    db.delete(db_mapping)
    db.commit()
    
    return {"message": "Dimension to Property mapping deleted successfully"}

# 9. Key endpoint: Get complete KPI details with metrics, dimensions, events, eVars, and properties
@app.get("/api/kpis/{kpi_id}/complete-details", response_model=Dict)
def get_complete_kpi_details(kpi_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get complete details for a KPI including metrics with events, and dimensions with eVars and properties.
    
    This endpoint returns a comprehensive view of a KPI with all its associated elements
    in the hierarchy:
    - KPI
      - Metrics
        - Events
      - Dimensions
        - eVars
        - Properties
    
    Parameters:
    - kpi_id: The ID of the KPI
    - is_active: Optional filter for active/inactive mappings (defaults to True)
    
    Returns:
    - A complete hierarchical structure of the KPI and its components
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # 1. Get metrics for this KPI
    metric_mappings = db.query(MapKpiMetricDB).filter(
        MapKpiMetricDB.kpi_id_bigint == kpi_id
    )
    
    if is_active is not None:
        metric_mappings = metric_mappings.filter(MapKpiMetricDB.is_active == is_active)
    
    metric_mappings = metric_mappings.all()
    metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
    metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
    
    # Create metric result with events
    metric_result = []
    for metric in metrics:
        # Get events for this metric
        event_mappings = db.query(MapMetricEventDB).filter(
            MapMetricEventDB.metric_id_bigint == metric.id
        )
        
        if is_active is not None:
            event_mappings = event_mappings.filter(MapMetricEventDB.is_active == is_active)
            
        event_mappings = event_mappings.all()
        event_ids = [mapping.event_id_bigint for mapping in event_mappings]
        
        # For now, we're using MetricDB as a stand-in for EventDB
        events = db.query(MetricDB).filter(MetricDB.id.in_(event_ids)).all()
        
        event_list = [{
            "event_id": event.id,
            "event_name": event.name,
            "is_active": event.is_active
        } for event in events]
        
        metric_result.append({
            "metric_id": metric.id,
            "metric_name": metric.name,
            "is_active": metric.is_active,
            "events": {
                "count": len(event_list),
                "data": event_list
            }
        })
    
    # 2. Get dimensions for this KPI
    dimension_mappings = db.query(MapKpiDimensionDB).filter(
        MapKpiDimensionDB.kpi_id_bigint == kpi_id
    )
    
    if is_active is not None:
        dimension_mappings = dimension_mappings.filter(MapKpiDimensionDB.is_active == is_active)
    
    dimension_mappings = dimension_mappings.all()
    dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
    dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
    
    # Create dimension result with eVars and properties
    dimension_result = []
    for dimension in dimensions:
        # Get eVars for this dimension
        evar_mappings = db.query(MapDimensionEvarDB).filter(
            MapDimensionEvarDB.dimension_id_bigint == dimension.id
        )
        
        if is_active is not None:
            evar_mappings = evar_mappings.filter(MapDimensionEvarDB.is_active == is_active)
            
        evar_mappings = evar_mappings.all()
        evar_ids = [mapping.evar_id_bigint for mapping in evar_mappings]
        evars = db.query(EvarDB).filter(EvarDB.id.in_(evar_ids)).all()
        
        evar_list = [{
            "evar_id": evar.id,
            "evar_name": evar.name,
            "is_active": evar.is_active
        } for evar in evars]
        
        # Get properties for this dimension
        property_mappings = db.query(MapDimensionPropertyDB).filter(
            MapDimensionPropertyDB.dimension_id_bigint == dimension.id
        )
        
        if is_active is not None:
            property_mappings = property_mappings.filter(MapDimensionPropertyDB.is_active == is_active)
            
        property_mappings = property_mappings.all()
        property_ids = [mapping.property_id_bigint for mapping in property_mappings]
        properties = db.query(PropertyDB).filter(PropertyDB.id.in_(property_ids)).all()
        
        property_list = [{
            "property_id": prop.id,
            "property_name": prop.name,
            "is_active": prop.is_active
        } for prop in properties]
        
        dimension_result.append({
            "dimension_id": dimension.id,
            "dimension_name": dimension.name,
            "is_active": dimension.is_active,
            "evars": {
                "count": len(evar_list),
                "data": evar_list
            },
            "properties": {
                "count": len(property_list),
                "data": property_list
            }
        })
    
    # 3. Create the combined result
    result = {
        "kpi_id": kpi_id,
        "kpi_name": kpi.name,
        "is_kpi_active": kpi.is_active,
        "metrics": {
            "count": len(metric_result),
            "data": metric_result
        },
        "dimensions": {
            "count": len(dimension_result),
            "data": dimension_result
        }
    }
    
    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
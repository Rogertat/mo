from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from sqlmodel import Session, select, desc, delete
from datetime import datetime
from typing import List, Optional, Dict, Any
from database import get_db
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, 
    MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB, 
    UserDB, KpiStructuredDetailsDB, Industry, AutotagConfigureDB, ProjectCompleteDetailsDB, 
    AuditDB, AuditLogDB, AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
)
from schemas import (
    Project, ProjectCreate, ProjectUpdate,
    CategoryCreate, CategoryUpdate, Platform,
    Environment, AnalyticsTool, User, UserCreate, UserLogin,
    EventCreate, EventUpdate, Category, IndustryResponse, IndustryCreateRequest,
    Audit, AuditCreate, AuditUpdate, AuditLog, AuditLogCreate, AuditLogUpdate,
    AnalyticsPresenceAudit, AnalyticsPresenceAuditCreate, AnalyticsPresenceAuditUpdate,
    AnalyticsPresenceScenario, AnalyticsPresenceScenarioCreate, AnalyticsPresenceScenarioUpdate,
    AnalyticsPresenceAuditRequest, AnalyticsPresenceAuditResponse, AnalyticsPresenceAuditSummary
)
from auth import create_user, authenticate_user, get_users, get_password_hash, verify_password
from services.comprehensive_audit_service import ComprehensiveAuditService
import json
import os
import traceback
import logging
from websocket_manager import websocket_manager
from websocket_auth import get_websocket_auth_middleware

logger = logging.getLogger(__name__)

# Constants to eliminate duplication
DATE_FORMAT = '%B %d, %Y'
PROJECT_NOT_FOUND = "Project not found"
EVENT_NOT_FOUND = "Event not found"
GOAL_NOT_FOUND = "Goal not found"
KPI_CATEGORY_NOT_FOUND = "KPI category not found"
KPI_NOT_FOUND = "KPI not found"

router = APIRouter()

# Sample data for metadata (unchanged)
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

# Sample data for entity tables (unchanged)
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

# Helper functions to reduce cognitive complexity
def init_projects(db: Session):
    """Initialize sample projects"""
    statement = select(ProjectDB)
    projects_exist = db.exec(statement).first()
    
    if not projects_exist:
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
        
        for project in sample_projects:
            db.add(project)
        db.commit()

def init_industries(db: Session):
    """Initialize sample industries"""
    statement = select(Industry)
    industries_exist = db.exec(statement).first()
    if not industries_exist:
        sample_industries = [
            "Banking",
            "Retail", 
            "Travel",
            "Healthcare",
            "Aviation",
            "Technology",
            "Other"
        ]
        
        for industry_name in sample_industries:
            industry = Industry(name=industry_name, is_active=True)
            db.add(industry)
        db.commit()

def init_entity_table(db: Session, model_class, data_key: str):
    """Generic helper to initialize entity tables"""
    statement = select(model_class)
    entities_exist = db.exec(statement).first()
    if not entities_exist:
        entities = [model_class(name=item) for item in SAMPLE_ENTITY_DATA[data_key]]
        for entity in entities:
            db.add(entity)
        db.commit()

def init_admin_user(db: Session):
    """Initialize admin user if no users exist"""
    statement = select(UserDB)
    users_exist = db.exec(statement).first()
    if not users_exist:
        admin_user = UserDB(
            name="Admin User",
            email="admin@example.com",
            role="admin",
            hashed_password=get_password_hash("admin123")
        )
        db.add(admin_user)
        db.commit()

# Refactored init_sample_data function with reduced complexity
def init_sample_data(db: Session):
    """Initialize all sample data - refactored to reduce complexity"""
    # Initialize projects
    init_projects(db)
    
    # Initialize industries
    init_industries(db)
    
    # Initialize entity tables using helper function
    init_entity_table(db, GoalDB, "goals")
    init_entity_table(db, KpiCategoryDB, "kpi_categories")
    init_entity_table(db, KpiDB, "kpis")
    init_entity_table(db, TypeDB, "type")
    init_entity_table(db, MetricDB, "metrics")
    init_entity_table(db, DimensionDB, "dimension")
    init_entity_table(db, EvarDB, "eVar")
    init_entity_table(db, PropertyDB, "property")
    
    # Initialize admin user
    init_admin_user(db)

# Metadata endpoints
@router.get("/api/industries", response_model=Dict, tags=["Metadata"])
def get_industries(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all industries from database with optional filtering"""
    statement = select(Industry)
    statement = statement.offset(skip).limit(limit).order_by(Industry.name)
    
    # Apply pagination and ordering
    statement = statement.offset(skip).limit(limit).order_by(Industry.name)
    industries = db.exec(statement).all()
    
    # Format response to match your existing pattern
    industries_data = []
    for industry in industries:
        industries_data.append({
            "id": industry.id,
            "name": industry.name,
            "is_active": industry.is_active  # Include is_active in response
        })
    
    return {"data": industries_data}

@router.post("/api/industries", response_model=IndustryResponse, status_code=201, tags=["Metadata"])
def create_industry(
    industry_data: IndustryCreateRequest,  # Use proper Pydantic model
    db: Session = Depends(get_db)
):
    """Create a new industry in database"""
    try:
        # Check if industry already exists
        statement = select(Industry).where(Industry.name.ilike(f"%{industry_data.name}%"))
        existing_industry = db.exec(statement).first()
        
        if existing_industry:
            raise HTTPException(status_code=400, detail="Industry already exists")
        
        # Create new industry
        new_industry = Industry(
            name=industry_data.name,
            is_active=industry_data.is_active
        )
        
        db.add(new_industry)
        db.commit()
        db.refresh(new_industry)
        
        return IndustryResponse(
            id=new_industry.id,
            name=new_industry.name,
            is_active=new_industry.is_active
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error creating industry: {str(e)}"
        )

@router.delete("/api/industries/{industry_id}", response_model=Dict, tags=["Metadata"])
def delete_industry(industry_id: int, db: Session = Depends(get_db)):
    """Delete an industry by ID from database"""
    try:
        # Find the industry
        industry_to_delete = db.get(Industry, industry_id)
        
        if industry_to_delete is None:
            raise HTTPException(status_code=404, detail="Industry not found")
        
        # Delete the industry
        db.delete(industry_to_delete)
        db.commit()
        
        return {"message": "Industry deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting industry: {str(e)}"
        )

@router.get("/api/platforms", response_model=Dict, tags=["Metadata"])
def get_platforms():
    return {"data": SAMPLE_METADATA["platforms"]}

@router.post("/api/platforms", response_model=Platform, status_code=201, tags=["Metadata"])
def create_platform(platform: Platform):
    """Create a new platform"""
    if any(pl["name"] == platform.name for pl in SAMPLE_METADATA["platforms"]):
        raise HTTPException(status_code=400, detail="Platform already exists")
    
    new_id = len(SAMPLE_METADATA["platforms"]) + 1
    new_platform = {"id": new_id, "name": platform.name}
    SAMPLE_METADATA["platforms"].append(new_platform)
    
    return new_platform

@router.delete("/api/platforms/{platform_id}", response_model=Dict, tags=["Metadata"])
def delete_platform(platform_id: int):
    """Delete a platform by ID"""
    global SAMPLE_METADATA
    platform_to_delete = next((pl for pl in SAMPLE_METADATA["platforms"] if pl["id"] == platform_id), None)
    
    if platform_to_delete is None:
        raise HTTPException(status_code=404, detail="Platform not found")
    
    SAMPLE_METADATA["platforms"].remove(platform_to_delete)
    
    return {"message": "Platform deleted successfully"}

@router.get("/api/environments", response_model=Dict, tags=["Metadata"])
def get_environments():
    return {"data": SAMPLE_METADATA["environments"]}

@router.post("/api/environments", response_model=Environment, status_code=201, tags=["Metadata"])
def create_environment(environment: Environment):
    """Create a new environment"""
    if any(env["name"] == environment.name for env in SAMPLE_METADATA["environments"]):
        raise HTTPException(status_code=400, detail="Environment already exists")
    
    new_id = len(SAMPLE_METADATA["environments"]) + 1
    new_environment = {"id": new_id, "name": environment.name}
    SAMPLE_METADATA["environments"].append(new_environment)
    
    return new_environment

@router.delete("/api/environments/{environment_id}", response_model=Dict, tags=["Metadata"])
def delete_environment(environment_id: int):
    """Delete an environment by ID"""
    global SAMPLE_METADATA
    environment_to_delete = next((env for env in SAMPLE_METADATA["environments"] if env["id"] == environment_id), None)
    
    if environment_to_delete is None:
        raise HTTPException(status_code=404, detail="Environment not found")
    
    SAMPLE_METADATA["environments"].remove(environment_to_delete)
    
    return {"message": "Environment deleted successfully"}

@router.get("/api/analytics-tools", response_model=Dict, tags=["Metadata"])
def get_analytics_tools():
    return {"data": SAMPLE_METADATA["analytics_tools"]}

@router.post("/api/analytics-tools", response_model=AnalyticsTool, status_code=201, tags=["Metadata"])
def create_analytics_tool(analytics_tool: AnalyticsTool):
    """Create a new analytics tool"""
    if any(tool["name"] == analytics_tool.name for tool in SAMPLE_METADATA["analytics_tools"]):
        raise HTTPException(status_code=400, detail="Analytics tool already exists")
    
    new_id = len(SAMPLE_METADATA["analytics_tools"]) + 1
    new_analytics_tool = {"id": new_id, "name": analytics_tool.name}
    SAMPLE_METADATA["analytics_tools"].append(new_analytics_tool)
    
    return new_analytics_tool

@router.delete("/api/analytics-tools/{analytics_tool_id}", response_model=Dict, tags=["Metadata"])
def delete_analytics_tool(analytics_tool_id: int):
    """Delete an analytics tool by ID"""
    global SAMPLE_METADATA
    analytics_tool_to_delete = next((tool for tool in SAMPLE_METADATA["analytics_tools"] if tool["id"] == analytics_tool_id), None)
    
    if analytics_tool_to_delete is None:
        raise HTTPException(status_code=404, detail="Analytics tool not found")
    
    SAMPLE_METADATA["analytics_tools"].remove(analytics_tool_to_delete)
    
    return {"message": "Analytics tool deleted successfully"}

# Helper function to build project query with filters
def build_project_query(
    owner: Optional[str] = None,
    project_type: Optional[str] = None,
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True
):
    """Build project query with optional filters"""
    statement = select(ProjectDB)
    
    # Apply filters
    if owner:
        statement = statement.where(ProjectDB.owner == owner)
    if project_type:
        statement = statement.where(ProjectDB.project_type == project_type)
    if industry:
        statement = statement.where(ProjectDB.project_industry == industry)
    if platform:
        statement = statement.where(ProjectDB.project_platform == platform)
    if environment:
        statement = statement.where(ProjectDB.project_environment == environment)
    if analytics_tool:
        statement = statement.where(ProjectDB.project_analytics_tool == analytics_tool)
    if is_active is not None:
        statement = statement.where(ProjectDB.is_active == is_active)

    # Sort by creation date descending
    return statement.order_by(desc(ProjectDB.created_date))

def get_industry_lookup(db: Session, projects: List[ProjectDB]) -> Dict[int, str]:
    """Get industry lookup dictionary for projects"""
    industry_lookup = {}
    if projects:
        industry_ids = [p.project_industry_id for p in projects if p.project_industry_id]
        if industry_ids:
            industry_statement = select(Industry).where(Industry.id.in_(industry_ids))
            industries = db.exec(industry_statement).all()
            industry_lookup = {ind.id: ind.name for ind in industries}
    return industry_lookup

def format_project_dict(project: ProjectDB, industry_name: Optional[str] = None) -> Dict:
    """Format project as dictionary for API response"""
    logger.debug(f"📋 Project {project.id} ({project.project_name}): XDR={project.xdr_status}, TagXpert={project.tagxpert_status}")
    
    return {
        'id': project.id,
        'title': project.title,
        'owner': project.owner,
        'created_date': project.created_date.strftime(DATE_FORMAT),
        'xdr_status': project.xdr_status,
        'tagxpert_status': project.tagxpert_status,
        'project_type': project.project_type,
        'project_name': project.project_name,
        'project_description': project.project_description,
        'project_industry': project.project_industry,
        'project_platform': project.project_platform,
        'project_domain_url': project.project_domain_url,
        'project_environment': project.project_environment,
        'project_analytics_tool': project.project_analytics_tool,
        'tag_management_type': project.tag_management_type,
        "has_details": False,  # Simplified - avoid relationship loading
        "project_industry_id": project.project_industry_id,
        "industry_name": industry_name,
    }

# Refactored get_projects function with reduced complexity
@router.get("/api/projects", response_model=Dict, tags=["Projects"])
def get_projects(
    owner: Optional[str] = None,
    project_type: Optional[str] = Query(None, alias="type"),
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db)
):
    """Get all projects or filter by query parameters - refactored to reduce complexity"""
    try:
        # Build query with filters
        statement = build_project_query(
            owner, project_type, industry, platform, 
            environment, analytics_tool, is_active
        )
        
        projects = db.exec(statement).all()
        
        # Get industry lookup once to optimize queries
        industry_lookup = get_industry_lookup(db, projects)
        
        # Convert projects to response format
        result = []
        for project in projects:
            # Safely get industry name without triggering relationship loading
            industry_name = None
            if project.project_industry_id and project.project_industry_id in industry_lookup:
                industry_name = industry_lookup[project.project_industry_id]
            
            project_dict = format_project_dict(project, industry_name)
            result.append(project_dict)
        
        return {
            'count': len(result),
            'projects': result
        }
        
    except Exception as e:
        logger.error(f"Error in get_projects: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error fetching projects: {str(e)}")

@router.get("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def get_project(project_id: int, db: Session = Depends(get_db)):
    """Get a specific project by ID"""
    try:
        project = db.get(ProjectDB, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)
        
        return {
            'id': project.id,
            'title': project.title,
            'owner': project.owner,
            'created_date': project.created_date.strftime(DATE_FORMAT),
            'xdr_status': project.xdr_status,
            'tagxpert_status': project.tagxpert_status,
            'project_type': project.project_type,
            'project_name': project.project_name,
            'project_description': project.project_description,
            'project_industry': project.project_industry,
            'project_platform': project.project_platform,
            'project_domain_url': project.project_domain_url,
            'project_environment': project.project_environment,
            'project_analytics_tool': project.project_analytics_tool,
            'tag_management_type': project.tag_management_type
        }
    except Exception as e:
        logger.error(f"Error fetching project {project_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/projects", response_model=Dict, status_code=201, tags=["Projects"])
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    """Create a new project"""
    try:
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
            project_analytics_tool=project.project_analytics_tool,
            tag_management_type=project.tag_management_type,
            project_industry_id=project.project_industry_id,
            is_active=project.is_active
        )
        
        db.add(db_project)
        db.commit()
        db.refresh(db_project)
        
        return {
            'id': db_project.id,
            'title': db_project.title,
            'owner': db_project.owner,
            'created_date': db_project.created_date.strftime(DATE_FORMAT),
            'xdr_status': db_project.xdr_status,
            'tagxpert_status': db_project.tagxpert_status,
            'project_type': db_project.project_type,
            'project_name': db_project.project_name,
            'project_description': db_project.project_description,
            'project_industry': db_project.project_industry,
            'project_platform': db_project.project_platform,
            'project_domain_url': db_project.project_domain_url,
            'project_environment': db_project.project_environment,
            'project_analytics_tool': db_project.project_analytics_tool,
            'tag_management_type': db_project.tag_management_type,
            "industry_id": db_project.project_industry_id,
            "industry_name": db_project.industry.name if db_project.industry else None
        }
    except Exception as e:
        logger.error(f"Error creating project: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

def update_project_fields(db_project: ProjectDB, project_update: ProjectUpdate):
    """Update project fields based on provided data"""
    field_mappings = [
        ('title', 'title'),
        ('owner', 'owner'),
        ('xdr_status', 'xdr_status'),
        ('tagxpert_status', 'tagxpert_status'),
        ('project_type', 'project_type'),
        ('project_name', 'project_name'),
        ('project_description', 'project_description'),
        ('project_industry', 'project_industry'),
        ('project_platform', 'project_platform'),
        ('project_domain_url', 'project_domain_url'),
        ('project_environment', 'project_environment'),
        ('project_analytics_tool', 'project_analytics_tool'),
        ('tag_management_type', 'tag_management_type'),
        ('is_active', 'is_active'),
    ]
    
    for update_field, db_field in field_mappings:
        update_value = getattr(project_update, update_field)
        if update_value is not None:
            setattr(db_project, db_field, update_value)

@router.put("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def update_project(project_id: int, project_update: ProjectUpdate, db: Session = Depends(get_db)):
    """Update an existing project"""
    try:
        db_project = db.get(ProjectDB, project_id)
        if db_project is None:
            raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)
        
        # Update fields using helper function
        update_project_fields(db_project, project_update)
        
        db.add(db_project)
        db.commit()
        db.refresh(db_project)
        
        return {
            'id': db_project.id,
            'title': db_project.title,
            'owner': db_project.owner,
            'created_date': db_project.created_date.strftime(DATE_FORMAT),
            'xdr_status': db_project.xdr_status,
            'tagxpert_status': db_project.tagxpert_status,
            'project_type': db_project.project_type,
            'project_name': db_project.project_name,
            'project_description': db_project.project_description,
            'project_industry': db_project.project_industry,
            'project_platform': db_project.project_platform,
            'project_domain_url': db_project.project_domain_url,
            'project_environment': db_project.project_environment,
            'project_analytics_tool': db_project.project_analytics_tool,
            'tag_management_type': db_project.tag_management_type
        }
    except Exception as e:
        logger.error(f"Error updating project {project_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def delete_project(project_id: int, db: Session = Depends(get_db)):
    """Soft delete a project by marking it inactive, and delete dependent KPI structured details."""
    try:
        # Step 1: Check if project exists
        db_project = db.get(ProjectDB, project_id)
        if db_project is None:
            raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)

        # Step 2: Delete dependent KPI structured details (optional)
        db.exec(delete(KpiStructuredDetailsDB).where(KpiStructuredDetailsDB.project_id == project_id))

        # Step 3: Soft delete the project
        db_project.is_active = False
        db.commit()

        return {"message": f"Project ID {project_id} marked as inactive instead of deletion."}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating project {project_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error while deleting project: {str(e)}"
        )

@router.put("/api/projects/{project_id}/status", response_model=Dict, tags=["Projects"])
def update_project_status(project_id: int, status_update: Dict[str, Any], db: Session = Depends(get_db)):
    """Update project status and stage based on completion milestones"""
    try:
        db_project = db.get(ProjectDB, project_id)
        if db_project is None:
            raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)
        
        # Update XDR status when goals are saved
        if "xdr_status" in status_update:
            db_project.xdr_status = status_update["xdr_status"]
            logger.info(f"Updated XDR status for project {project_id} to {status_update['xdr_status']}")
        
        # Update Auto-Tag status when Auto-Tag button is clicked
        if "tagxpert_status" in status_update:
            db_project.tagxpert_status = status_update["tagxpert_status"]
            logger.info(f"Updated TagXpert status for project {project_id} to {status_update['tagxpert_status']}")
        
        db.add(db_project)
        db.commit()
        db.refresh(db_project)
        
        logger.info(f"Project {project_id} status updated successfully - XDR: {db_project.xdr_status}, TagXpert: {db_project.tagxpert_status}")
        
        return {
            'id': db_project.id,
            'title': db_project.title,
            'xdr_status': db_project.xdr_status,
            'tagxpert_status': db_project.tagxpert_status,
            'message': 'Project status updated successfully'
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating project status: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error updating project status: {str(e)}")

# User Management endpoints
@router.post("/api/register", response_model=User, tags=["Users"])
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    """Register a new user"""
    try:
        # Check if user with email already exists
        statement = select(UserDB).where(UserDB.email == user.email)
        db_user = db.exec(statement).first()
        if db_user:
            raise HTTPException(status_code=400, detail="Email already registered")
        
        # Create new user
        return create_user(db, user)
    except Exception as e:
        logger.error(f"Error registering user: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/login", response_model=User, tags=["Users"])
def login(user_login: UserLogin, db: Session = Depends(get_db)):
    """Login user"""
    try:
        user = authenticate_user(db, user_login.email, user_login.password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        return user
    except Exception as e:
        logger.error(f"Error during login: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/users", response_model=List[User], tags=["Users"])
def list_users(
    role: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """List all registered users with optional filtering by role."""
    try:
        return get_users(db, skip, limit, role)
    except Exception as e:
        logger.error(f"Error listing users: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# Helper function to format event data
def format_event_data(event: EventDB) -> Dict:
    """Format event data for API response"""
    return {
        "id": event.id, 
        "name": event.name, 
        "is_active": event.is_active,
        "Context": event.Context,
        "Adobe_Analytics_Name": event.Adobe_Analytics_Name,
        "Status": event.Status,
        "Platforms": event.Platforms,
        "Description": event.Description,
        "WhereWhenToSet": event.WhereWhenToSet,
        "SetExample": event.SetExample,
        "KeyNotes": event.KeyNotes,
        "Type": event.Type,
        "visibility": event.visibility,
        "tech_spec_trigger": event.tech_spec_trigger,
        "tech_spec_metric": event.tech_spec_metric,
        "tech_spec_dimension": event.tech_spec_dimension,
        "datalayer_trigger": event.datalayer_trigger,
        "datalayer_event_name": event.datalayer_event_name,
        "datalayer_path": event.datalayer_path,
        "unique_event_recording": event.unique_event_recording,
        "event_scope": event.event_scope,
        "event_trigger_type": event.event_trigger_type
    }

def create_event_from_data(event: EventCreate) -> EventDB:
    """Create EventDB instance from EventCreate data"""
    return EventDB(
        name=event.name,
        is_active=event.is_active,
        Context=event.Context,
        Adobe_Analytics_Name=event.Adobe_Analytics_Name,
        Status=event.Status,
        Platforms=event.Platforms,
        Description=event.Description,
        WhereWhenToSet=event.WhereWhenToSet,
        SetExample=event.SetExample,
        KeyNotes=event.KeyNotes,
        Type=event.Type,
        visibility=event.visibility,
        tech_spec_trigger=event.tech_spec_trigger,
        tech_spec_metric=event.tech_spec_metric,
        tech_spec_dimension=event.tech_spec_dimension,
        datalayer_trigger=event.datalayer_trigger,
        datalayer_event_name=event.datalayer_event_name,
        datalayer_path=event.datalayer_path,
        unique_event_recording=event.unique_event_recording,
        event_scope=event.event_scope,
        event_trigger_type=event.event_trigger_type
    )

def update_event_fields(db_event: EventDB, event_update: EventUpdate):
    """Update event fields based on provided data"""
    field_mappings = [
        ('name', 'name'),
        ('is_active', 'is_active'),
        ('Context', 'Context'),
        ('Adobe_Analytics_Name', 'Adobe_Analytics_Name'),
        ('Status', 'Status'),
        ('Platforms', 'Platforms'),
        ('Description', 'Description'),
        ('WhereWhenToSet', 'WhereWhenToSet'),
        ('SetExample', 'SetExample'),
        ('KeyNotes', 'KeyNotes'),
        ('Type', 'Type'),
        ('visibility', 'visibility'),
        ('tech_spec_trigger', 'tech_spec_trigger'),
        ('tech_spec_metric', 'tech_spec_metric'),
        ('tech_spec_dimension', 'tech_spec_dimension'),
        ('datalayer_trigger', 'datalayer_trigger'),
        ('datalayer_event_name', 'datalayer_event_name'),
        ('datalayer_path', 'datalayer_path'),
        ('unique_event_recording', 'unique_event_recording'),
        ('event_scope', 'event_scope'),
        ('event_trigger_type', 'event_trigger_type'),
    ]
    
    # Special handling for name field (check for duplicates)
    if event_update.name is not None and event_update.name != db_event.name:
        # This will be handled by the caller to avoid complexity
        db_event.name = event_update.name
    
    # Update other fields
    for update_field, db_field in field_mappings[1:]:  # Skip name as it's handled above
        update_value = getattr(event_update, update_field)
        if update_value is not None:
            setattr(db_event, db_field, update_value)

# Event Management endpoints
@router.get("/api/events", response_model=Dict, tags=["Events"])
def get_events(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all events with optional filtering"""
    try:
        statement = select(EventDB)
        
        if is_active is not None:
            statement = statement.where(EventDB.is_active == is_active)
        
        # Get total count first
        total_events = db.exec(statement).all()
        total_count = len(total_events)
        
        # Apply pagination
        statement = statement.offset(skip).limit(limit)
        events = db.exec(statement).all()
        
        return {
            "count": total_count,
            "data": [format_event_data(event) for event in events]
        }
    except Exception as e:
        logger.error(f"Error fetching events: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def get_event(event_id: int, db: Session = Depends(get_db)):
    """Get a specific event by ID"""
    try:
        event = db.get(EventDB, event_id)
        if event is None:
            raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
        
        return format_event_data(event)
    except Exception as e:
        logger.error(f"Error fetching event {event_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/events", response_model=Dict, status_code=201, tags=["Events"])
def create_event(event: EventCreate, db: Session = Depends(get_db)):
    """Create a new event"""
    try:
        if event.name:
            statement = select(EventDB).where(EventDB.name == event.name)
            existing_event = db.exec(statement).first()
            if existing_event:
                raise HTTPException(status_code=400, detail="Event with this name already exists")
        
        db_event = create_event_from_data(event)
        db.add(db_event)
        db.commit()
        db.refresh(db_event)
        
        return format_event_data(db_event)
    except Exception as e:
        logger.error(f"Error creating event: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def update_event(event_id: int, event_update: EventUpdate, db: Session = Depends(get_db)):
    """Update an existing event"""
    try:
        db_event = db.get(EventDB, event_id)
        if db_event is None:
            raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
        
        # Check for name duplication if name is being updated
        if event_update.name is not None and event_update.name != db_event.name:
            statement = select(EventDB).where(EventDB.name == event_update.name)
            existing_event = db.exec(statement).first()
            if existing_event:
                raise HTTPException(status_code=400, detail="Event with this name already exists")
        
        # Update fields using helper function
        update_event_fields(db_event, event_update)
        
        db.add(db_event)
        db.commit()
        db.refresh(db_event)
        
        return format_event_data(db_event)
    except Exception as e:
        logger.error(f"Error updating event {event_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def delete_event(event_id: int, db: Session = Depends(get_db)):
    """Delete an event"""
    try:
        db_event = db.get(EventDB, event_id)
        if db_event is None:
            raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
        
        db.delete(db_event)
        db.commit()
        
        return {"message": "Event deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting event {event_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# Goals Management endpoints
@router.get("/api/goals", response_model=Dict, tags=["Goals"])
def get_goals(db: Session = Depends(get_db)):
    """Get all goals"""
    try:
        statement = select(GoalDB)
        goals = db.exec(statement).all()
        return {
            "count": len(goals),
            "data": [{"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals]
        }
    except Exception as e:
        logger.error(f"Error fetching goals: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def get_goal(goal_id: int, db: Session = Depends(get_db)):
    """Get a specific goal by ID"""
    try:
        goal = db.get(GoalDB, goal_id)
        if goal is None:
            raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
        
        return {"id": goal.id, "name": goal.name, "is_active": goal.is_active}
    except Exception as e:
        logger.error(f"Error fetching goal {goal_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/goals", response_model=Dict, status_code=201, tags=["Goals"])
def create_goal(goal: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new goal"""
    try:
        db_goal = GoalDB(name=goal.name, is_active=goal.is_active)
        
        db.add(db_goal)
        db.commit()
        db.refresh(db_goal)
        
        return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}
    except Exception as e:
        logger.error(f"Error creating goal: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def update_goal(goal_id: int, goal_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing goal"""
    try:
        db_goal = db.get(GoalDB, goal_id)
        if db_goal is None:
            raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
        
        # Update fields if provided
        if goal_update.name is not None:
            db_goal.name = goal_update.name
        if goal_update.is_active is not None:
            db_goal.is_active = goal_update.is_active
        
        db.add(db_goal)
        db.commit()
        db.refresh(db_goal)
        
        return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}
    except Exception as e:
        logger.error(f"Error updating goal {goal_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def delete_goal(goal_id: int, db: Session = Depends(get_db)):
    """Delete a goal"""
    try:
        db_goal = db.get(GoalDB, goal_id)
        if db_goal is None:
            raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
        
        db.delete(db_goal)
        db.commit()
        
        return {"message": "Goal deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting goal {goal_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# KPI Management endpoints
@router.get("/api/kpi-categories", response_model=Dict, tags=["KPIs"])
def get_kpi_categories(db: Session = Depends(get_db)):
    """Get all KPI categories"""
    try:
        statement = select(KpiCategoryDB)
        categories = db.exec(statement).all()
        return {
            "count": len(categories),
            "data": [{"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in categories]
        }
    except Exception as e:
        logger.error(f"Error fetching KPI categories: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def get_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI category by ID"""
    try:
        category = db.get(KpiCategoryDB, category_id)
        if category is None:
            raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
        
        return {"id": category.id, "name": category.name, "is_active": category.is_active}
    except Exception as e:
        logger.error(f"Error fetching KPI category {category_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/kpi-categories", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi_category(category: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI category"""
    try:
        db_category = KpiCategoryDB(name=category.name, is_active=category.is_active)
        
        db.add(db_category)
        db.commit()
        db.refresh(db_category)
        
        return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}
    except Exception as e:
        logger.error(f"Error creating KPI category: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def update_kpi_category(category_id: int, category_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI category"""
    try:
        db_category = db.get(KpiCategoryDB, category_id)
        if db_category is None:
            raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
        
        # Update fields if provided
        if category_update.name is not None:
            db_category.name = category_update.name
        if category_update.is_active is not None:
            db_category.is_active = category_update.is_active
        
        db.add(db_category)
        db.commit()
        db.refresh(db_category)
        
        return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}
    except Exception as e:
        logger.error(f"Error updating KPI category {category_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a KPI category"""
    try:
        db_category = db.get(KpiCategoryDB, category_id)
        if db_category is None:
            raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
        
        db.delete(db_category)
        db.commit()
        
        return {"message": "KPI category deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting KPI category {category_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/kpis", response_model=Dict, tags=["KPIs"])
def get_kpis(db: Session = Depends(get_db)):
    """Get all KPIs"""
    try:
        statement = select(KpiDB)
        kpis = db.exec(statement).all()
        return {
            "count": len(kpis),
            "data": [{"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis]
        }
    except Exception as e:
        logger.error(f"Error fetching KPIs: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def get_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI by ID"""
    try:
        kpi = db.get(KpiDB, kpi_id)
        if kpi is None:
            raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
        
        return {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active}
    except Exception as e:
        logger.error(f"Error fetching KPI {kpi_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/kpis", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi(kpi: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI"""
    try:
        db_kpi = KpiDB(name=kpi.name, is_active=kpi.is_active)
        
        db.add(db_kpi)
        db.commit()
        db.refresh(db_kpi)
        
        return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}
    except Exception as e:
        logger.error(f"Error creating KPI: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def update_kpi(kpi_id: int, kpi_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI"""
    try:
        db_kpi = db.get(KpiDB, kpi_id)
        if db_kpi is None:
            raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
        
        # Update fields if provided
        if kpi_update.name is not None:
            db_kpi.name = kpi_update.name
        if kpi_update.is_active is not None:
            db_kpi.is_active = kpi_update.is_active
        
        db.add(db_kpi)
        db.commit()
        db.refresh(db_kpi)
        
        return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}
    except Exception as e:
        logger.error(f"Error updating KPI {kpi_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Delete a KPI"""
    try:
        db_kpi = db.get(KpiDB, kpi_id)
        if db_kpi is None:
            raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
        
        db.delete(db_kpi)
        db.commit()
        
        return {"message": "KPI deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting KPI {kpi_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# Analytics Configuration endpoints
@router.get("/api/evars", response_model=Dict, tags=["Analytics Configuration"])
def get_evars(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all evars with optional filtering"""
    try:
        statement = select(EvarDB)
        
        if is_active is not None:
            statement = statement.where(EvarDB.is_active == is_active)
        
        # Get total count first
        total_evars = db.exec(statement).all()
        total_count = len(total_evars)
        
        # Apply pagination
        statement = statement.offset(skip).limit(limit)
        evars = db.exec(statement).all()
        
        return {
            "count": total_count,
            "data": [{
                "id": evar.id,
                "name": evar.name,
                "is_active": evar.is_active           
            } for evar in evars]
        }
    except Exception as e:
        logger.error(f"Error fetching evars: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/props", response_model=Dict, tags=["Analytics Configuration"])
def get_properties(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all properties with optional filtering"""
    try:
        statement = select(PropertyDB)
        
        if is_active is not None:
            statement = statement.where(PropertyDB.is_active == is_active)
        
        # Get total count first
        total_properties = db.exec(statement).all()
        total_count = len(total_properties)
        
        # Apply pagination
        statement = statement.offset(skip).limit(limit)
        properties = db.exec(statement).all()
        
        return {
            "count": total_count,
            "data": [{
                "id": prop.id,
                "name": prop.name,
                "is_active": prop.is_active
            } for prop in properties]
        }
    except Exception as e:
        logger.error(f"Error fetching properties: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise
    
@router.get("/api/dashboard-counts", response_model=Dict, tags=["Dashboard"])
def get_dashboard_counts(db: Session = Depends(get_db)):
    try:
        # Total Active Projects
        active_projects_statement = select(ProjectDB).where(ProjectDB.is_active == True)
        total_projects = len(db.exec(active_projects_statement).all())
        # Total Goals
        total_goals = len(db.exec(select(GoalDB)).all())
        # Total Active Websites (count of non-null, non-empty project_domain_url for active projects)
        websites_statement = select(ProjectDB).where(
            ProjectDB.project_domain_url.isnot(None),
            ProjectDB.project_domain_url != "",
            ProjectDB.is_active == True
        )
        total_websites = len(db.exec(websites_statement).all())
        return {
            "total_websites": total_websites,
            "total_projects": total_projects,
            "total_goals": total_goals
        }
    except Exception as e:
        logger.error(f"Error fetching dashboard counts: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/dashboard/deploy-status/configurations", response_model=Dict, tags=["Dashboard"])
def get_deploy_status_configurations_count(db: Session = Depends(get_db)):
    """
    Get the count of completed configurations for the Deploy Status section.
    
    Logic:
    - Joins autotag_configure and project_complete_details tables on project_id
    - Filters for is_active = 1 on both tables
    - Checks auto_tag_status = "completed" in autotag_configure table
    - Returns the total count as configurations_count
    """
    try:
        # Import the join function from sqlmodel
        from sqlmodel import select, join
        
        # Create the join query with distinct project_id to avoid duplicates
        query = select(AutotagConfigureDB.project_id).distinct() \
            .join(ProjectCompleteDetailsDB, AutotagConfigureDB.project_id == ProjectCompleteDetailsDB.project_id) \
            .join(ProjectDB, AutotagConfigureDB.project_id == ProjectDB.id) \
            .where(
                ProjectCompleteDetailsDB.is_active == True,
                ProjectDB.is_active == True,
                AutotagConfigureDB.auto_tag_status == "completed"
            )
        
        # Execute the query and count the distinct project_ids
        configurations = db.exec(query).all()
        configurations_count = len(configurations)
        
        return {
            "configurations_count": configurations_count
        }
        
    except Exception as e:
        logger.error(f"Error getting deploy status configurations count: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

@router.get("/api/dashboard/autotag-stats", response_model=Dict, tags=["Dashboard"])
def get_autotag_statistics(db: Session = Depends(get_db)):
    """
    Get autotag statistics for the dashboard.
    
    Logic:
    - Joins autotag_configure and project_complete_details tables on project_id
    - Filters for is_active = 1 on both tables and ProjectDB.is_active = 1
    - Counts unique project_ids for each category:
      - Auto Tags Initiated: Projects with auto_tag_status = "configured"
      - Successful Integrations: Projects with auto_tag_status = "configured" OR "completed"
      - Integration Errors: Projects with auto_tag_status = "configured" OR "failed"
    - Uses sets to ensure no duplicate project counts within each category
    """
    try:
        # Import the join function from sqlmodel
        from sqlmodel import select, join
        
        # Base query for joining tables
        base_query = select(AutotagConfigureDB.project_id, AutotagConfigureDB.auto_tag_status).distinct() \
            .join(ProjectCompleteDetailsDB, AutotagConfigureDB.project_id == ProjectCompleteDetailsDB.project_id) \
            .join(ProjectDB, AutotagConfigureDB.project_id == ProjectDB.id) \
            .where(
                ProjectCompleteDetailsDB.is_active == True,
                ProjectDB.is_active == True
            )
        
        # Execute the base query to get all distinct project configurations
        all_configurations = db.exec(base_query).all()
        
        # Count by status
        auto_tags_initiated = 0
        successful_integrations = 0
        integration_errors = 0
        
        # Track unique projects for each category to avoid duplicates
        configured_projects = set()
        completed_projects = set()
        failed_projects = set()
        
        for config in all_configurations:
            project_id = config.project_id
            status = config.auto_tag_status
            
            if status == "configured":
                configured_projects.add(project_id)
            elif status == "completed":
                completed_projects.add(project_id)
            elif status == "failed":
                failed_projects.add(project_id)
        
        # Count unique projects for each category
        auto_tags_initiated = len(configured_projects)
        successful_integrations = len(configured_projects.union(completed_projects))  # Projects that are either configured OR completed
        integration_errors = len(configured_projects.union(failed_projects))  # Projects that are either configured OR failed
        
        return {
            "auto_tags_initiated": auto_tags_initiated,
            "successful_integrations": successful_integrations,
            "integration_errors": integration_errors
        }
        
    except Exception as e:
        logger.error(f"Error getting autotag statistics: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

@router.get("/api/dashboard/xrapper/validated-projects", response_model=Dict, tags=["Dashboard"])
def get_xrapper_validated_projects_count(db: Session = Depends(get_db)):
    """
    Get the count of unique projects validated by xrapper (successful integrations).
    Logic:
    - Join autotag_configure and project_complete_details on project_id
    - Filter: autotag_configure.auto_tag_status = 'completed', project_complete_details.is_active = 1
    - Count unique project_id
    """
    try:
        from sqlmodel import select
        query = select(AutotagConfigureDB.project_id).distinct() \
            .join(ProjectCompleteDetailsDB, AutotagConfigureDB.project_id == ProjectCompleteDetailsDB.project_id) \
            .join(ProjectDB, AutotagConfigureDB.project_id == ProjectDB.id) \
            .where(
                AutotagConfigureDB.auto_tag_status == "completed",
                ProjectCompleteDetailsDB.is_active == True,
                ProjectDB.is_active == True
            )
        result = db.exec(query).all()
        validated_projects_count = len(result)
        return {"validated_projects_count": validated_projects_count}
    except Exception as e:
        logger.error(f"Error getting xrapper validated projects count: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

def validate_project_details(project_details: Dict) -> Dict:
    """Validate and ensure project details have required structure"""
    if not isinstance(project_details, dict):
        logger.warning(f"Warning: project_details is not a dictionary: {type(project_details)}")
        project_details = {}
    
    # Ensure goals is a list
    if "goals" not in project_details or not isinstance(project_details.get("goals"), list):
        logger.warning(f"Warning: goals is missing or not a list: {project_details.get('goals')}")
        project_details["goals"] = []
    
    return project_details

def generate_config_content(project_details: Dict, autotag_form: Dict) -> str:
    """Generate configuration file content"""
    return f"""# Configuration example for testing the FastAPI service
# Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(project_details, indent=4, default=str)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(autotag_form, indent=4, default=str)}
"""

def write_config_file(config_content: str):
    """Write configuration content to file"""
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config_example.py")
    logger.debug(f"Writing to config file at: {config_path}")
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(config_content)

@router.post("/api/config/save", 
             response_model=Dict[str, Any],
             responses={
                 200: {"description": "Config saved successfully"},
                 500: {"description": "Error saving config"}
             })
async def save_config_file(request: Request):
    """
    Save project details and autotag form data to config_example.py
    Refactored to reduce cognitive complexity
    """
    try:
        # Get the request data
        data = await request.json()
        
        # Extract project details and autotag form data
        project_details = data.get("project_details", {})
        autotag_form = data.get("autotag_form", {})
        
        # Log the received data for debugging
        logger.debug(f"Received project details: {json.dumps(project_details, indent=2)}")
        logger.debug(f"Received autotag form: {json.dumps(autotag_form, indent=2)}")
        
        # Validate and ensure the project_details has the required structure
        project_details = validate_project_details(project_details)
            
        # Generate the config file content
        config_content = generate_config_content(project_details, autotag_form)
        
        # Write to the config file
        write_config_file(config_content)
        
        logger.info("Config file updated successfully")
        
        return {
            "status": "success",
            "message": "Config file updated successfully",
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        # Log the error
        logger.error(f"Error saving config: {str(e)}")
        traceback_str = traceback.format_exc()
        logger.error(f"Traceback: {traceback_str}")
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save config file: {str(e)}"
        )

# Audit Management endpoints
@router.get("/api/audits", response_model=Dict, tags=["Audits"])
def get_audits(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all audits with optional filtering"""
    try:
        statement = select(AuditDB)
        
        # Apply filters
        if project_id:
            statement = statement.where(AuditDB.project_id == project_id)
        if status:
            statement = statement.where(AuditDB.status == status)
        
        # Get total count first
        total_audits = db.exec(statement).all()
        total_count = len(total_audits)
        
        # Apply pagination and ordering
        statement = statement.offset(skip).limit(limit).order_by(desc(AuditDB.created_date))
        audits = db.exec(statement).all()
        
        return {
            "count": total_count,
            "data": [{
                "id": audit.id,
                "project_id": audit.project_id,
                "project_name": audit.project_name,
                "analytics_tool": audit.analytics_tool,
                "platform": audit.platform,
                "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
                "tag_health": audit.tag_health,
                "status": audit.status,
                "created_date": audit.created_date.isoformat(),
                "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
            } for audit in audits]
        }
    except Exception as e:
        logger.error(f"Error fetching audits: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def get_audit(audit_id: int, db: Session = Depends(get_db)):
    """Get a specific audit by ID"""
    try:
        audit = db.get(AuditDB, audit_id)
        if audit is None:
            raise HTTPException(status_code=404, detail="Audit not found")
        
        return {
            "id": audit.id,
            "project_id": audit.project_id,
            "project_name": audit.project_name,
            "analytics_tool": audit.analytics_tool,
            "platform": audit.platform,
            "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
            "tag_health": audit.tag_health,
            "status": audit.status,
            "created_date": audit.created_date.isoformat(),
            "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error fetching audit {audit_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/audits", response_model=Dict, status_code=201, tags=["Audits"])
def create_audit(audit: AuditCreate, db: Session = Depends(get_db)):
    """Create a new audit"""
    try:
        # Verify project exists
        project = db.get(ProjectDB, audit.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # Set project_name from project if not provided
        project_name = audit.project_name or project.title
        
        db_audit = AuditDB(
            project_id=audit.project_id,
            project_name=project_name,
            analytics_tool=audit.analytics_tool,
            platform=audit.platform,
            audit_date=audit.audit_date,
            tag_health=audit.tag_health,
            status=audit.status
        )
        
        db.add(db_audit)
        db.commit()
        db.refresh(db_audit)
        
        return {
            "id": db_audit.id,
            "project_id": db_audit.project_id,
            "project_name": db_audit.project_name,
            "analytics_tool": db_audit.analytics_tool,
            "platform": db_audit.platform,
            "audit_date": db_audit.audit_date.isoformat() if db_audit.audit_date else None,
            "tag_health": db_audit.tag_health,
            "status": db_audit.status,
            "created_date": db_audit.created_date.isoformat(),
            "updated_date": db_audit.updated_date.isoformat() if db_audit.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error creating audit: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def update_audit(audit_id: int, audit_update: AuditUpdate, db: Session = Depends(get_db)):
    """Update an existing audit"""
    try:
        db_audit = db.get(AuditDB, audit_id)
        if db_audit is None:
            raise HTTPException(status_code=404, detail="Audit not found")
        
        # Update fields if provided
        if audit_update.project_id is not None:
            # Verify new project exists
            project = db.get(ProjectDB, audit_update.project_id)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
            db_audit.project_id = audit_update.project_id
        
        if audit_update.project_name is not None:
            db_audit.project_name = audit_update.project_name
        if audit_update.analytics_tool is not None:
            db_audit.analytics_tool = audit_update.analytics_tool
        if audit_update.platform is not None:
            db_audit.platform = audit_update.platform
        if audit_update.audit_date is not None:
            db_audit.audit_date = audit_update.audit_date
        if audit_update.tag_health is not None:
            db_audit.tag_health = audit_update.tag_health
        if audit_update.status is not None:
            db_audit.status = audit_update.status
        
        # Update the updated_date
        db_audit.updated_date = datetime.now()
        
        db.add(db_audit)
        db.commit()
        db.refresh(db_audit)
        
        return {
            "id": db_audit.id,
            "project_id": db_audit.project_id,
            "project_name": db_audit.project_name,
            "analytics_tool": db_audit.analytics_tool,
            "platform": db_audit.platform,
            "audit_date": db_audit.audit_date.isoformat() if db_audit.audit_date else None,
            "tag_health": db_audit.tag_health,
            "status": db_audit.status,
            "created_date": db_audit.created_date.isoformat(),
            "updated_date": db_audit.updated_date.isoformat() if db_audit.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error updating audit {audit_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def delete_audit(audit_id: int, db: Session = Depends(get_db)):
    """Delete an audit"""
    try:
        db_audit = db.get(AuditDB, audit_id)
        if db_audit is None:
            raise HTTPException(status_code=404, detail="Audit not found")
        
        db.delete(db_audit)
        db.commit()
        
        return {"message": "Audit deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting audit {audit_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/projects/{project_id}/audits", response_model=Dict, tags=["Audits"])
def get_project_audits(project_id: int, db: Session = Depends(get_db)):
    """Get all audits for a specific project"""
    try:
        # Verify project exists
        project = db.get(ProjectDB, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        
        statement = select(AuditDB).where(AuditDB.project_id == project_id).order_by(desc(AuditDB.created_date))
        audits = db.exec(statement).all()
        
        return {
            "project_id": project_id,
            "project_name": project.title,
            "count": len(audits),
            "audits": [{
                "id": audit.id,
                "project_id": audit.project_id,
                "project_name": audit.project_name,
                "analytics_tool": audit.analytics_tool,
                "platform": audit.platform,
                "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
                "tag_health": audit.tag_health,
                "status": audit.status,
                "created_date": audit.created_date.isoformat(),
                "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
            } for audit in audits]
        }
    except Exception as e:
        logger.error(f"Error fetching project audits for project {project_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# AuditLog Management endpoints
@router.get("/api/audit-logs", response_model=Dict, tags=["AuditLogs"])
def get_audit_logs(
    project_id: Optional[int] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all audit logs with optional filtering"""
    try:
        statement = select(AuditLogDB)
        
        # Apply filters
        if project_id:
            statement = statement.where(AuditLogDB.project_id == project_id)
        if min_score is not None:
            statement = statement.where(AuditLogDB.score >= min_score)
        if max_score is not None:
            statement = statement.where(AuditLogDB.score <= max_score)
        
        # Get total count first
        total_audit_logs = db.exec(statement).all()
        total_count = len(total_audit_logs)
        
        # Apply pagination and ordering
        statement = statement.offset(skip).limit(limit).order_by(desc(AuditLogDB.created_date))
        audit_logs = db.exec(statement).all()
        
        return {
            "count": total_count,
            "data": [{
                "id": audit_log.id,
                "project_id": audit_log.project_id,
                "project_name": audit_log.project_name,
                "tag_detected": audit_log.tag_detected,
                "issues_found": audit_log.issues_found,
                "score": audit_log.score,
                "full_analysis": audit_log.full_analysis,
                "created_date": audit_log.created_date.isoformat(),
                "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
            } for audit_log in audit_logs]
        }
    except Exception as e:
        logger.error(f"Error fetching audit logs: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def get_audit_log(audit_log_id: int, db: Session = Depends(get_db)):
    """Get a specific audit log by ID"""
    try:
        audit_log = db.get(AuditLogDB, audit_log_id)
        if audit_log is None:
            raise HTTPException(status_code=404, detail="Audit log not found")
        
        return {
            "id": audit_log.id,
            "project_id": audit_log.project_id,
            "project_name": audit_log.project_name,
            "tag_detected": audit_log.tag_detected,
            "issues_found": audit_log.issues_found,
            "score": audit_log.score,
            "full_analysis": audit_log.full_analysis,
            "created_date": audit_log.created_date.isoformat(),
            "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error fetching audit log {audit_log_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.post("/api/audit-logs", response_model=Dict, status_code=201, tags=["AuditLogs"])
def create_audit_log(audit_log: AuditLogCreate, db: Session = Depends(get_db)):
    """Create a new audit log"""
    try:
        # Verify project exists
        project = db.get(ProjectDB, audit_log.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # Set project_name from project if not provided
        project_name = audit_log.project_name or project.title
        
        db_audit_log = AuditLogDB(
            project_id=audit_log.project_id,
            project_name=project_name,
            tag_detected=audit_log.tag_detected,
            issues_found=audit_log.issues_found,
            score=audit_log.score,
            full_analysis=audit_log.full_analysis
        )
        
        db.add(db_audit_log)
        db.commit()
        db.refresh(db_audit_log)
        
        return {
            "id": db_audit_log.id,
            "project_id": db_audit_log.project_id,
            "project_name": db_audit_log.project_name,
            "tag_detected": db_audit_log.tag_detected,
            "issues_found": db_audit_log.issues_found,
            "score": db_audit_log.score,
            "full_analysis": db_audit_log.full_analysis,
            "created_date": db_audit_log.created_date.isoformat(),
            "updated_date": db_audit_log.updated_date.isoformat() if db_audit_log.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error creating audit log: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.put("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def update_audit_log(audit_log_id: int, audit_log_update: AuditLogUpdate, db: Session = Depends(get_db)):
    """Update an existing audit log"""
    try:
        db_audit_log = db.get(AuditLogDB, audit_log_id)
        if db_audit_log is None:
            raise HTTPException(status_code=404, detail="Audit log not found")
        
        # Update fields if provided
        if audit_log_update.project_id is not None:
            # Verify new project exists
            project = db.get(ProjectDB, audit_log_update.project_id)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
            db_audit_log.project_id = audit_log_update.project_id
        
        if audit_log_update.project_name is not None:
            db_audit_log.project_name = audit_log_update.project_name
        if audit_log_update.tag_detected is not None:
            db_audit_log.tag_detected = audit_log_update.tag_detected
        if audit_log_update.issues_found is not None:
            db_audit_log.issues_found = audit_log_update.issues_found
        if audit_log_update.score is not None:
            db_audit_log.score = audit_log_update.score
        if audit_log_update.full_analysis is not None:
            db_audit_log.full_analysis = audit_log_update.full_analysis
        
        # Update the updated_date
        db_audit_log.updated_date = datetime.now()
        
        db.add(db_audit_log)
        db.commit()
        db.refresh(db_audit_log)
        
        return {
            "id": db_audit_log.id,
            "project_id": db_audit_log.project_id,
            "project_name": db_audit_log.project_name,
            "tag_detected": db_audit_log.tag_detected,
            "issues_found": db_audit_log.issues_found,
            "score": db_audit_log.score,
            "full_analysis": db_audit_log.full_analysis,
            "created_date": db_audit_log.created_date.isoformat(),
            "updated_date": db_audit_log.updated_date.isoformat() if db_audit_log.updated_date else None
        }
    except Exception as e:
        logger.error(f"Error updating audit log {audit_log_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.delete("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def delete_audit_log(audit_log_id: int, db: Session = Depends(get_db)):
    """Delete an audit log"""
    try:
        db_audit_log = db.get(AuditLogDB, audit_log_id)
        if db_audit_log is None:
            raise HTTPException(status_code=404, detail="Audit log not found")
        
        db.delete(db_audit_log)
        db.commit()
        
        return {"message": "Audit log deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting audit log {audit_log_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

@router.get("/api/projects/{project_id}/audit-logs", response_model=Dict, tags=["AuditLogs"])
def get_project_audit_logs(project_id: int, db: Session = Depends(get_db)):
    """Get all audit logs for a specific project"""
    try:
        # Verify project exists
        project = db.get(ProjectDB, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        
        statement = select(AuditLogDB).where(AuditLogDB.project_id == project_id).order_by(desc(AuditLogDB.created_date))
        audit_logs = db.exec(statement).all()
        
        return {
            "project_id": project_id,
            "project_name": project.title,
            "count": len(audit_logs),
            "audit_logs": [{
                "id": audit_log.id,
                "project_id": audit_log.project_id,
                "project_name": audit_log.project_name,
                "tag_detected": audit_log.tag_detected,
                "issues_found": audit_log.issues_found,
                "score": audit_log.score,
                "full_analysis": audit_log.full_analysis,
                "created_date": audit_log.created_date.isoformat(),
                "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
            } for audit_log in audit_logs]
        }
    except Exception as e:
        logger.error(f"Error fetching project audit logs for project {project_id}: {str(e)}")
        db.rollback()  # Explicitly rollback on error
        raise

# ============================================================================
# Analytics Presence Audit Endpoints
# ============================================================================

@router.post("/api/analytics-presence-audit/run", response_model=AnalyticsPresenceAuditResponse, tags=["AnalyticsPresenceAudit"])
async def run_analytics_presence_audit(request: AnalyticsPresenceAuditRequest, db: Session = Depends(get_db)):
    """Run advanced analytics presence audit with real-time logs."""
    try:
        # Check pool health before starting
        from database import get_connection_pool_status
        pool_status = get_connection_pool_status()
        
        if pool_status['utilization_percentage'] > 80:
            logger.warning(f"⚠️ Connection pool at {pool_status['utilization_percentage']}% capacity")
            raise HTTPException(
                status_code=503, 
                detail="Server busy, please try again"
            )
        
        # Verify project exists
        project = db.get(ProjectDB, request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {request.project_id} not found")

        # Generate session ID immediately
        import uuid
        audit_session_id = f"audit_{uuid.uuid4()}"
        
        # Create audit record immediately in database
        from models import AnalyticsPresenceAuditDB
        audit_record = AnalyticsPresenceAuditDB(
            audit_session_id=audit_session_id,
            project_id=request.project_id,
            url=request.url,
            overall_status="RUNNING",
            health_score=0,
            total_scenarios=0,
            passed_scenarios=0,
            failed_scenarios=0,
            warning_scenarios=0,
            recommendations=["Audit in progress..."]
        )
        db.add(audit_record)
        db.commit()
        db.refresh(audit_record)  # Refresh to get the generated ID
        
        # Return session ID and audit ID immediately
        response = AnalyticsPresenceAuditResponse(
                audit_session_id=audit_session_id,
                status="RUNNING",
                message="Audit started successfully",
            audit_id=audit_record.id,  # Return the actual audit ID
            task_id=None,
        )
        
        # Start audit in background (don't await)
        import asyncio
        asyncio.create_task(run_audit_background(db, request, audit_session_id, audit_record.id))
        
        return response
        
    except Exception as e:
        db.rollback()
        logger.error(f"Audit failed: {str(e)}")
        raise
    finally:
        # Force session closure for long operations
        db.close()

async def run_audit_background(db: Session, request: AnalyticsPresenceAuditRequest, audit_session_id: str, audit_id: int):
    """Run the actual audit in the background"""
    try:
        # Create a new database session for background task
        from database import get_db
        background_db = next(get_db())
        
        service = ComprehensiveAuditService(background_db)
        result = await service.create_comprehensive_audit(
            project_id=request.project_id,
            url=request.url,
            audit_depth=request.audit_depth,
            audit_session_id=audit_session_id,
            audit_id=audit_id
        )
        
        logger.info(f"Background audit completed successfully for session: {audit_session_id}")
        return result
    except Exception as e:
        logger.error(f"Background audit failed: {e}")
        # Update existing audit record to failed status
        try:
            from models import AnalyticsPresenceAuditDB
            from sqlmodel import select
            statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            audit_record = background_db.exec(statement).first()
            if audit_record:
                audit_record.overall_status = "FAILED"
                audit_record.recommendations = ["Audit failed to complete"]
                background_db.commit()
                logger.info(f"Updated audit record to failed for session: {audit_session_id}")
        except Exception as db_error:
            logger.error(f"Failed to update audit record: {db_error}")

@router.get("/api/analytics-presence-audit/status/{task_id}", tags=["AnalyticsPresenceAudit"])
async def get_analytics_audit_status(task_id: str):
    """Get the status of an analytics audit task"""
    try:
        from services.celery_tasks import get_task_status
        
        # Get task status using Celery
        status_result = get_task_status.delay(task_id).get(timeout=5)
        
        return {
            "task_id": task_id,
            "status": status_result.get('status', 'UNKNOWN'),
            "progress_percentage": status_result.get('progress_percentage', 0),
            "current_activity": status_result.get('current_activity', 'Processing'),
            "result": status_result.get('result'),
            "error": status_result.get('error')
        }
        
    except Exception as e:
        logger.error(f"Error getting task status for {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get task status: {str(e)}")

@router.get("/api/analytics-presence-audit/core-logics", response_model=Dict, tags=["AnalyticsPresenceAudit"])
def get_core_audit_logics():
    """Get information about the 10 core analytics audit logics"""
    return {
        "total_logics": 10,
        "core_logics": [
            {
                "id": 1,
                "name": "Default Analytics Code Presence Detection",
                "description": "Detects AppMeasurement.js, Adobe Launch, and Legacy DTM implementations"
            },
            {
                "id": 2,
                "name": "Implementation Type Detection",
                "description": "Identifies server-side SDK, Launch, direct AppMeasurement, or legacy DTM"
            },
            {
                "id": 3,
                "name": "PageName Reporting Validation",
                "description": "Validates meaningful pageName parameters in analytics calls"
            },
            {
                "id": 4,
                "name": "Environment Detection",
                "description": "Detects multiple container environments (Dev/QA/Prod) via RSID/MID values"
            },
            {
                "id": 5,
                "name": "SPA Implementation Detection",
                "description": "Identifies SPA frameworks and virtual pageview tracking"
            },
            {
                "id": 6,
                "name": "Server-side Implementation Detection",
                "description": "Detects Edge Network/Web SDK implementations"
            },
            {
                "id": 7,
                "name": "Error Page Tagging",
                "description": "Validates pageType='errorPage' on 404 pages"
            },
            {
                "id": 8,
                "name": "Multiple Report Suites",
                "description": "Checks for multiple RSID configurations"
            },
            {
                "id": 9,
                "name": "Custom Link Events",
                "description": "Detects s.tl() calls and pe='lnk_o' parameters"
            },
            {
                "id": 10,
                "name": "Form Analytics",
                "description": "Comprehensive form tracking (load, start, error, drop, complete events)"
            }
        ],
        "features": [
            "Multi-source detection (page source, network requests, DOM inspection, console logs)",
            "Confidence scoring (high/medium/low)",
            "Comprehensive evidence collection",
            "Smart recommendations based on findings",
            "Real-time network monitoring",
            "Form analytics with 5 event types",
            "SPA detection and virtual pageview tracking"
        ]
    }

@router.get("/api/analytics-presence-audit/summary", response_model=AnalyticsPresenceAuditSummary, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_summary(db: Session = Depends(get_db)):
    """Get summary statistics for analytics presence audits"""
    service = ComprehensiveAuditService(db)
    summary = service.get_audit_summary()
    
    return AnalyticsPresenceAuditSummary(**summary)

@router.get("/api/analytics-presence-audit/{audit_session_id}", response_model=AnalyticsPresenceAudit, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit(audit_session_id: str, db: Session = Depends(get_db)):
    """Get analytics presence audit results by session ID"""
    from services.analytics_presence_service import AnalyticsPresenceService
    
    service = AnalyticsPresenceService(db)
    audit = service.get_audit_by_session_id(audit_session_id)
    
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    return audit

@router.get("/api/analytics-presence-audit", response_model=List[AnalyticsPresenceAudit], tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audits(
    project_id: Optional[int] = Query(None, description="Filter by project ID"),
    limit: int = Query(50, ge=1, le=100, description="Number of results to return"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    db: Session = Depends(get_db)
):
    """Get analytics presence audits with optional filtering"""
    statement = select(AnalyticsPresenceAuditDB)
    
    if project_id is not None:
        statement = statement.where(AnalyticsPresenceAuditDB.project_id == project_id)
    
    statement = statement.order_by(desc(AnalyticsPresenceAuditDB.created_date)).offset(offset).limit(limit)
    audits = db.exec(statement).all()
    
    return audits

@router.get("/api/projects/{project_id}/analytics-presence-audits", response_model=Dict, tags=["AnalyticsPresenceAudit"])
def get_project_analytics_presence_audits(project_id: int, db: Session = Depends(get_db)):
    """Get all analytics presence audits for a specific project"""
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    
    statement = select(AnalyticsPresenceAuditDB).where(AnalyticsPresenceAuditDB.project_id == project_id).order_by(desc(AnalyticsPresenceAuditDB.created_date))
    audits = db.exec(statement).all()
    
    return {
        "project_id": project_id,
        "project_name": project.title,
        "count": len(audits),
        "audits": [{
            "id": audit.id,
            "audit_session_id": audit.audit_session_id,
            "url": audit.url,
            "overall_status": audit.overall_status,
            "health_score": audit.health_score,
            "total_scenarios": audit.total_scenarios,
            "passed_scenarios": audit.passed_scenarios,
            "failed_scenarios": audit.failed_scenarios,
            "warning_scenarios": audit.warning_scenarios,
            "created_date": audit.created_date.isoformat(),
            "recommendations": audit.recommendations
        } for audit in audits]
    }

@router.get("/api/analytics-presence-audit/{audit_id}/scenarios", response_model=List[AnalyticsPresenceScenario], tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_scenarios(audit_id: int, db: Session = Depends(get_db)):
    """Get all scenarios for a specific analytics presence audit"""
    # Verify audit exists
    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    statement = select(AnalyticsPresenceScenarioDB).where(AnalyticsPresenceScenarioDB.audit_id == audit_id).order_by(AnalyticsPresenceScenarioDB.scenario_id)
    scenarios = db.exec(statement).all()
    
    return scenarios

@router.delete("/api/analytics-presence-audit/{audit_id}", tags=["AnalyticsPresenceAudit"])
def delete_analytics_presence_audit(audit_id: int, db: Session = Depends(get_db)):
    """Delete an analytics presence audit and all its scenarios"""
    from services.analytics_presence_service import AnalyticsPresenceService
    
    service = AnalyticsPresenceService(db)
    success = service.delete_audit(audit_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    return {"message": "Analytics presence audit deleted successfully"}

@router.get("/api/analytics-presence-audit/{audit_session_id}/logs", tags=["AnalyticsPresenceAudit"])
def get_audit_logs(audit_session_id: str):
    """Get audit logs for a specific audit session"""
    from services.audit_logger import AuditLogManager
    
    try:
        logs = AuditLogManager.get_audit_logs(audit_session_id)
        return {
            "audit_session_id": audit_session_id,
            "logs": logs,
            "count": len(logs)
        }
    except Exception as e:
        logger.error(f"Error retrieving audit logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit logs")

@router.get("/api/analytics-presence-audit/{audit_session_id}/status", tags=["AnalyticsPresenceAudit"])
def get_audit_status(audit_session_id: str, db: Session = Depends(get_db)):
    """Get real-time audit status and progress"""
    from services.audit_logger import AuditLogManager
    from sqlmodel import select
    
    try:
        # Get audit logs for real-time status (non-blocking)
        logs = []
        try:
            logs = AuditLogManager.get_audit_logs(audit_session_id)
        except Exception as log_error:
            logger.warning(f"Could not fetch audit logs for {audit_session_id}: {log_error}")
        
        # Get audit record from database with timeout protection
        audit = None
        try:
            statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            audit = db.exec(statement).first()
        except Exception as db_error:
            logger.error(f"Database error fetching audit {audit_session_id}: {db_error}")
            # Return a minimal status to prevent frontend polling failures
            return {
                "audit_session_id": audit_session_id,
                "status": "RUNNING",
                "progress_percentage": 0,
                "current_activity": "Processing...",
                "error": "Database temporarily unavailable"
            }
        
        # Calculate real-time status from logs
        real_time_status = {
            "audit_session_id": audit_session_id,
            "status": "RUNNING",
            "progress_percentage": 0,
            "current_activity": "Initializing...",
            "total_logs": len(logs),
            "last_activity": None,
            "start_time": None,
            "estimated_completion": None
        }
        
        if logs:
            # Get the latest log entry
            latest_log = logs[-1]
            real_time_status["last_activity"] = latest_log.get("message", "")
            real_time_status["start_time"] = logs[0].get("timestamp", "") if logs else None
            
            # Extract progress information from logs
            for log in reversed(logs):  # Check from most recent
                message = log.get("message", "")
                if "progress_percentage" in str(log):
                    # Try to extract progress from log data
                    try:
                        import json
                        if "data" in log and isinstance(log["data"], dict):
                            if "progress_percentage" in log["data"]:
                                real_time_status["progress_percentage"] = log["data"]["progress_percentage"]
                        elif "progress_percentage" in message:
                            # Extract from message
                            import re
                            match = re.search(r'progress_percentage["\']?\s*:\s*(\d+)', message)
                            if match:
                                real_time_status["progress_percentage"] = int(match.group(1))
                    except:
                        pass
                
                if "current_activity" in str(log):
                    try:
                        if "data" in log and isinstance(log["data"], dict):
                            if "current_activity" in log["data"]:
                                real_time_status["current_activity"] = log["data"]["current_activity"]
                    except:
                        pass
                
                # Check for completion
                if "completed" in message.lower() or "finished" in message.lower():
                    real_time_status["status"] = "COMPLETED"
                    real_time_status["progress_percentage"] = 100
                    break
        
        # If audit exists in database, update status
        if audit:
            real_time_status["status"] = audit.overall_status
            real_time_status["health_score"] = audit.health_score
            real_time_status["total_scenarios"] = audit.total_scenarios
            real_time_status["passed_scenarios"] = audit.passed_scenarios
            real_time_status["failed_scenarios"] = audit.failed_scenarios
            real_time_status["warning_scenarios"] = audit.warning_scenarios
            
            # Check for completion - be more inclusive of completion statuses
            if audit.overall_status in ["PASS", "WARN", "FAIL", "COMPLETED", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL"]:
                real_time_status["status"] = "COMPLETED"
                real_time_status["progress_percentage"] = 100
                real_time_status["current_activity"] = "Audit completed"
                logger.info(f"Audit {audit_session_id} marked as completed with status: {audit.overall_status}")
        
        return real_time_status
        
    except Exception as e:
        logger.error(f"Error retrieving audit status: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit status")

# WebSocket endpoint moved to websocket_routes.py to avoid duplication
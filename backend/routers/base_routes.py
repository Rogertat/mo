from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlmodel import Session, select, desc, delete
from datetime import datetime
from typing import List, Optional, Dict, Any
from database import get_db
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, 
    MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB, 
    UserDB, KpiStructuredDetailsDB, Industry
)
from schemas import (
    Project, ProjectCreate, ProjectUpdate,
    CategoryCreate, CategoryUpdate, Platform,
    Environment, AnalyticsTool, User, UserCreate, UserLogin,
    EventCreate, EventUpdate, Category, IndustryResponse, IndustryCreateRequest
)
from auth import create_user, authenticate_user, get_users, get_password_hash, verify_password
import json
import os
import traceback
import logging

logger = logging.getLogger(__name__)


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

# Updated init sample data helper with SQLModel syntax
def init_sample_data(db: Session):
    # Check if projects already exist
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
        
    statement = select(Industry)  # Use Industry, not IndustryDB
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
            industry = Industry(name=industry_name, is_active=True)  # Use Industry
            db.add(industry)
        db.commit()
    
    # Initialize sample data for new entity tables using SQLModel syntax
    # Goals
    statement = select(GoalDB)
    goals_exist = db.exec(statement).first()
    if not goals_exist:
        goals = [GoalDB(name=goal) for goal in SAMPLE_ENTITY_DATA["goals"]]
        for goal in goals:
            db.add(goal)
        db.commit()
    
    # KPI Categories
    statement = select(KpiCategoryDB)
    categories_exist = db.exec(statement).first()
    if not categories_exist:
        categories = [KpiCategoryDB(name=cat) for cat in SAMPLE_ENTITY_DATA["kpi_categories"]]
        for category in categories:
            db.add(category)
        db.commit()
    
    # KPIs
    statement = select(KpiDB)
    kpis_exist = db.exec(statement).first()
    if not kpis_exist:
        kpis = [KpiDB(name=kpi) for kpi in SAMPLE_ENTITY_DATA["kpis"]]
        for kpi in kpis:
            db.add(kpi)
        db.commit()
    
    # Types
    statement = select(TypeDB)
    types_exist = db.exec(statement).first()
    if not types_exist:
        types = [TypeDB(name=t) for t in SAMPLE_ENTITY_DATA["type"]]
        for type_item in types:
            db.add(type_item)
        db.commit()
    
    # Metrics
    statement = select(MetricDB)
    metrics_exist = db.exec(statement).first()
    if not metrics_exist:
        metrics = [MetricDB(name=metric) for metric in SAMPLE_ENTITY_DATA["metrics"]]
        for metric in metrics:
            db.add(metric)
        db.commit()
    
    # Dimensions
    statement = select(DimensionDB)
    dimensions_exist = db.exec(statement).first()
    if not dimensions_exist:
        dimensions = [DimensionDB(name=dim) for dim in SAMPLE_ENTITY_DATA["dimension"]]
        for dimension in dimensions:
            db.add(dimension)
        db.commit()
    
    # eVars
    statement = select(EvarDB)
    evars_exist = db.exec(statement).first()
    if not evars_exist:
        evars = [EvarDB(name=evar) for evar in SAMPLE_ENTITY_DATA["eVar"]]
        for evar in evars:
            db.add(evar)
        db.commit()
    
    # Properties
    statement = select(PropertyDB)
    properties_exist = db.exec(statement).first()
    if not properties_exist:
        properties = [PropertyDB(name=prop) for prop in SAMPLE_ENTITY_DATA["property"]]
        for property_item in properties:
            db.add(property_item)
        db.commit()
    
    # Create a sample admin user if no users exist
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
    
    # Get total count first
    total_industries = db.exec(statement).all()
    total_count = len(total_industries)
    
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
        industry_to_delete = db.get(IndustryDB, industry_id)
        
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

# Project Management endpoints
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
    """Get all projects or filter by query parameters"""
    try:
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
        statement = statement.order_by(desc(ProjectDB.created_date))
        
        projects = db.exec(statement).all()
        
        # Get industry lookup once to optimize queries
        industry_lookup = {}
        if projects:
            industry_ids = [p.project_industry_id for p in projects if p.project_industry_id]
            if industry_ids:
                industry_statement = select(Industry).where(Industry.id.in_(industry_ids))
                industries = db.exec(industry_statement).all()
                industry_lookup = {ind.id: ind.name for ind in industries}
        
        # Convert datetime to string format for response
        result = []
        for project in projects:
            # Safely get industry name without triggering relationship loading
            industry_name = None
            if project.project_industry_id and project.project_industry_id in industry_lookup:
                industry_name = industry_lookup[project.project_industry_id]
            
            logger.debug(f"📋 Project {project.id} ({project.project_name}): XDR={project.xdr_status}, TagXpert={project.tagxpert_status}")
                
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
                'project_analytics_tool': project.project_analytics_tool,
                "has_details": False,  # Simplified - avoid relationship loading
                "project_industry_id": project.project_industry_id,
                "industry_name": industry_name,
            }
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
    project = db.get(ProjectDB, project_id)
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

@router.post("/api/projects", response_model=Dict, status_code=201, tags=["Projects"])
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
        project_analytics_tool=project.project_analytics_tool,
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
        'project_analytics_tool': db_project.project_analytics_tool,
        "industry_id": db_project.project_industry_id,
        "industry_name": db_project.industry.name if db_project.industry else None
    }

@router.put("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def update_project(project_id: int, project_update: ProjectUpdate, db: Session = Depends(get_db)):
    """Update an existing project"""
    db_project = db.get(ProjectDB, project_id)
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
    if project_update.is_active is not None:
        db_project.is_active = project_update.is_active
    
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

@router.delete("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def delete_project(project_id: int, db: Session = Depends(get_db)):
    """Soft delete a project by marking it inactive, and delete dependent KPI structured details."""
    try:
        # Step 1: Check if project exists
        db_project = db.get(ProjectDB, project_id)
        if db_project is None:
            raise HTTPException(status_code=404, detail="Project not found")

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
    db_project = db.get(ProjectDB, project_id)
    if db_project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    
    try:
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
    # Check if user with email already exists
    statement = select(UserDB).where(UserDB.email == user.email)
    db_user = db.exec(statement).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create new user
    return create_user(db, user)

@router.post("/api/login", response_model=User, tags=["Users"])
def login(user_login: UserLogin, db: Session = Depends(get_db)):
    """Login user"""
    user = authenticate_user(db, user_login.email, user_login.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    return user

@router.get("/api/users", response_model=List[User], tags=["Users"])
def list_users(
    role: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """List all registered users with optional filtering by role."""
    return get_users(db, skip, limit, role)

# Event Management endpoints
@router.get("/api/events", response_model=Dict, tags=["Events"])
def get_events(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all events with optional filtering"""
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
        "data": [{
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
        } for event in events]
    }

@router.get("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def get_event(event_id: int, db: Session = Depends(get_db)):
    """Get a specific event by ID"""
    event = db.get(EventDB, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    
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

@router.post("/api/events", response_model=Dict, status_code=201, tags=["Events"])
def create_event(event: EventCreate, db: Session = Depends(get_db)):
    """Create a new event"""
    if event.name:
        statement = select(EventDB).where(EventDB.name == event.name)
        existing_event = db.exec(statement).first()
        if existing_event:
            raise HTTPException(status_code=400, detail="Event with this name already exists")
    
    db_event = EventDB(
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
    db.add(db_event)
    db.commit()
    db.refresh(db_event)
    
    return {
        "id": db_event.id, 
        "name": db_event.name, 
        "is_active": db_event.is_active,
        "Context": db_event.Context,
        "Adobe_Analytics_Name": db_event.Adobe_Analytics_Name,
        "Status": db_event.Status,
        "Platforms": db_event.Platforms,
        "Description": db_event.Description,
        "WhereWhenToSet": db_event.WhereWhenToSet,
        "SetExample": db_event.SetExample,
        "KeyNotes": db_event.KeyNotes,
        "Type": db_event.Type,
        "visibility": db_event.visibility,
        "tech_spec_trigger": db_event.tech_spec_trigger,
        "tech_spec_metric": db_event.tech_spec_metric,
        "tech_spec_dimension": db_event.tech_spec_dimension,
        "datalayer_trigger": db_event.datalayer_trigger,
        "datalayer_event_name": db_event.datalayer_event_name,
        "datalayer_path": db_event.datalayer_path,
        "unique_event_recording": db_event.unique_event_recording,
        "event_scope": db_event.event_scope,
        "event_trigger_type": db_event.event_trigger_type
    }

@router.put("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def update_event(event_id: int, event_update: EventUpdate, db: Session = Depends(get_db)):
    """Update an existing event"""
    db_event = db.get(EventDB, event_id)
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    
    # Update fields if provided
    if event_update.name is not None and event_update.name != db_event.name:
        statement = select(EventDB).where(EventDB.name == event_update.name)
        existing_event = db.exec(statement).first()
        if existing_event:
            raise HTTPException(status_code=400, detail="Event with this name already exists")
        db_event.name = event_update.name
    
    if event_update.is_active is not None:
        db_event.is_active = event_update.is_active
    if event_update.Context is not None:
        db_event.Context = event_update.Context
    if event_update.Adobe_Analytics_Name is not None:
        db_event.Adobe_Analytics_Name = event_update.Adobe_Analytics_Name
    if event_update.Status is not None:
        db_event.Status = event_update.Status
    if event_update.Platforms is not None:
        db_event.Platforms = event_update.Platforms
    if event_update.Description is not None:
        db_event.Description = event_update.Description
    if event_update.WhereWhenToSet is not None:
        db_event.WhereWhenToSet = event_update.WhereWhenToSet
    if event_update.SetExample is not None:
        db_event.SetExample = event_update.SetExample
    if event_update.KeyNotes is not None:
        db_event.KeyNotes = event_update.KeyNotes
    if event_update.Type is not None:
        db_event.Type = event_update.Type
    if event_update.visibility is not None:
        db_event.visibility = event_update.visibility
    if event_update.tech_spec_trigger is not None:
        db_event.tech_spec_trigger = event_update.tech_spec_trigger
    if event_update.tech_spec_metric is not None:
        db_event.tech_spec_metric = event_update.tech_spec_metric
    if event_update.tech_spec_dimension is not None:
        db_event.tech_spec_dimension = event_update.tech_spec_dimension
    if event_update.datalayer_trigger is not None:
        db_event.datalayer_trigger = event_update.datalayer_trigger
    if event_update.datalayer_event_name is not None:
        db_event.datalayer_event_name = event_update.datalayer_event_name
    if event_update.datalayer_path is not None:
        db_event.datalayer_path = event_update.datalayer_path
    if event_update.unique_event_recording is not None:
        db_event.unique_event_recording = event_update.unique_event_recording
    if event_update.event_scope is not None:
        db_event.event_scope = event_update.event_scope
    if event_update.event_trigger_type is not None:
        db_event.event_trigger_type = event_update.event_trigger_type
    
    db.add(db_event)
    db.commit()
    db.refresh(db_event)
    
    return {
        "id": db_event.id, 
        "name": db_event.name, 
        "is_active": db_event.is_active,
        "Context": db_event.Context,
        "Adobe_Analytics_Name": db_event.Adobe_Analytics_Name,
        "Status": db_event.Status,
        "Platforms": db_event.Platforms,
        "Description": db_event.Description,
        "WhereWhenToSet": db_event.WhereWhenToSet,
        "SetExample": db_event.SetExample,
        "KeyNotes": db_event.KeyNotes,
        "Type": db_event.Type,
        "visibility": db_event.visibility,
        "tech_spec_trigger": db_event.tech_spec_trigger,
        "tech_spec_metric": db_event.tech_spec_metric,
        "tech_spec_dimension": db_event.tech_spec_dimension,
        "datalayer_trigger": db_event.datalayer_trigger,
        "datalayer_event_name": db_event.datalayer_event_name,
        "datalayer_path": db_event.datalayer_path,
        "unique_event_recording": db_event.unique_event_recording,
        "event_scope": db_event.event_scope,
        "event_trigger_type": db_event.event_trigger_type
    }

@router.delete("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def delete_event(event_id: int, db: Session = Depends(get_db)):
    """Delete an event"""
    db_event = db.get(EventDB, event_id)
    if db_event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    
    db.delete(db_event)
    db.commit()
    
    return {"message": "Event deleted successfully"}

# Goals Management endpoints
@router.get("/api/goals", response_model=Dict, tags=["Goals"])
def get_goals(db: Session = Depends(get_db)):
    """Get all goals"""
    statement = select(GoalDB)
    goals = db.exec(statement).all()
    return {
        "count": len(goals),
        "data": [{"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals]
    }

@router.get("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def get_goal(goal_id: int, db: Session = Depends(get_db)):
    """Get a specific goal by ID"""
    goal = db.get(GoalDB, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    return {"id": goal.id, "name": goal.name, "is_active": goal.is_active}

@router.post("/api/goals", response_model=Dict, status_code=201, tags=["Goals"])
def create_goal(goal: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new goal"""
    db_goal = GoalDB(name=goal.name, is_active=goal.is_active)
    
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@router.put("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def update_goal(goal_id: int, goal_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing goal"""
    db_goal = db.get(GoalDB, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Update fields if provided
    if goal_update.name is not None:
        db_goal.name = goal_update.name
    if goal_update.is_active is not None:
        db_goal.is_active = goal_update.is_active
    
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@router.delete("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def delete_goal(goal_id: int, db: Session = Depends(get_db)):
    """Delete a goal"""
    db_goal = db.get(GoalDB, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    db.delete(db_goal)
    db.commit()
    
    return {"message": "Goal deleted successfully"}

# KPI Management endpoints
@router.get("/api/kpi-categories", response_model=Dict, tags=["KPIs"])
def get_kpi_categories(db: Session = Depends(get_db)):
    """Get all KPI categories"""
    statement = select(KpiCategoryDB)
    categories = db.exec(statement).all()
    return {
        "count": len(categories),
        "data": [{"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in categories]
    }

@router.get("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def get_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI category by ID"""
    category = db.get(KpiCategoryDB, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    return {"id": category.id, "name": category.name, "is_active": category.is_active}

@router.post("/api/kpi-categories", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi_category(category: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI category"""
    db_category = KpiCategoryDB(name=category.name, is_active=category.is_active)
    
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@router.put("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def update_kpi_category(category_id: int, category_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI category"""
    db_category = db.get(KpiCategoryDB, category_id)
    if db_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Update fields if provided
    if category_update.name is not None:
        db_category.name = category_update.name
    if category_update.is_active is not None:
        db_category.is_active = category_update.is_active
    
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@router.delete("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a KPI category"""
    db_category = db.get(KpiCategoryDB, category_id)
    if db_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    db.delete(db_category)
    db.commit()
    
    return {"message": "KPI category deleted successfully"}

@router.get("/api/kpis", response_model=Dict, tags=["KPIs"])
def get_kpis(db: Session = Depends(get_db)):
    """Get all KPIs"""
    statement = select(KpiDB)
    kpis = db.exec(statement).all()
    return {
        "count": len(kpis),
        "data": [{"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis]
    }

@router.get("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def get_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI by ID"""
    kpi = db.get(KpiDB, kpi_id)
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    return {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active}

@router.post("/api/kpis", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi(kpi: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI"""
    db_kpi = KpiDB(name=kpi.name, is_active=kpi.is_active)
    
    db.add(db_kpi)
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@router.put("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def update_kpi(kpi_id: int, kpi_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI"""
    db_kpi = db.get(KpiDB, kpi_id)
    if db_kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Update fields if provided
    if kpi_update.name is not None:
        db_kpi.name = kpi_update.name
    if kpi_update.is_active is not None:
        db_kpi.is_active = kpi_update.is_active
    
    db.add(db_kpi)
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@router.delete("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Delete a KPI"""
    db_kpi = db.get(KpiDB, kpi_id)
    if db_kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
    db.delete(db_kpi)
    db.commit()
    
    return {"message": "KPI deleted successfully"}

# Analytics Configuration endpoints
@router.get("/api/evars", response_model=Dict, tags=["Analytics Configuration"])
def get_evars(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all evars with optional filtering"""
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

@router.get("/api/props", response_model=Dict, tags=["Analytics Configuration"])
def get_properties(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all properties with optional filtering"""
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
    
@router.get("/api/dashboard-counts", response_model=Dict, tags=["Dashboard"])
def get_dashboard_counts(db: Session = Depends(get_db)):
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

@router.post("/api/config/save", 
             response_model=Dict[str, Any],
             responses={
                 200: {"description": "Config saved successfully"},
                 500: {"description": "Error saving config"}
             })
async def save_config_file(request: Request):
    """
    Save project details and autotag form data to config_example.py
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
        
        # Ensure the project_details has the required structure
        if not isinstance(project_details, dict):
            logger.warning(f"Warning: project_details is not a dictionary: {type(project_details)}")
            project_details = {}
        
        # Ensure goals is a list
        if "goals" not in project_details or not isinstance(project_details.get("goals"), list):
            logger.warning(f"Warning: goals is missing or not a list: {project_details.get('goals')}")
            project_details["goals"] = []
            
        # Generate the config file content
        config_content = f"""# Configuration example for testing the FastAPI service
# Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(project_details, indent=4, default=str)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(autotag_form, indent=4, default=str)}
"""
        
        # Write to the config file
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config_example.py")
        logger.debug(f"Writing to config file at: {config_path}")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(config_content)
        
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
# main.py
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, DateTime, desc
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

# Define SQLAlchemy models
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

# SQLAdmin Model View
class ProjectAdmin(ModelView, model=ProjectDB):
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

# Setup SQLAdmin
authentication_backend = AdminAuth(secret_key="supersecretkey")
admin = Admin(app, engine, authentication_backend=authentication_backend)
admin.add_view(ProjectAdmin)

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


# API Routes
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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
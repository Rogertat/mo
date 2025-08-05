import pytest
import asyncio
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool
from unittest.mock import Mock, patch
import os
import sys

# Add the parent directory to the path so we can import our modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app
from database import get_db
from models import UserDB, ProjectDB, GoalDB, KpiDB, MetricDB
from auth import get_password_hash

# Create in-memory database for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = None

def override_get_db():
    """Override the database dependency for testing"""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="function")
def db_session():
    """Create a fresh database session for each test"""
    global TestingSessionLocal
    
    # Create tables
    SQLModel.metadata.create_all(bind=engine)
    
    # Create session
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Override the dependency
    app.dependency_overrides[get_db] = override_get_db
    
    # Create session for test
    db = TestingSessionLocal()
    
    yield db
    
    # Cleanup
    db.close()
    SQLModel.metadata.drop_all(bind=engine)
    app.dependency_overrides.clear()

@pytest.fixture
def client(db_session):
    """Create a test client with database session"""
    with TestClient(app) as test_client:
        yield test_client

@pytest.fixture
def sample_user_data():
    """Sample user data for testing"""
    return {
        "name": "Test User",
        "email": "test@example.com",
        "password": "testpassword123",
        "role": "user"
    }

@pytest.fixture
def sample_project_data():
    """Sample project data for testing"""
    return {
        "title": "Test Project",
        "description": "A test project",
        "project_type": "test",
        "domain": "test.com"
    }

@pytest.fixture
def sample_goal_data():
    """Sample goal data for testing"""
    return {
        "name": "Test Goal",
        "description": "A test goal",
        "is_active": True
    }

@pytest.fixture
def sample_kpi_data():
    """Sample KPI data for testing"""
    return {
        "name": "Test KPI",
        "description": "A test KPI",
        "is_active": True
    }

@pytest.fixture
def sample_metric_data():
    """Sample metric data for testing"""
    return {
        "name": "Test Metric",
        "description": "A test metric",
        "is_active": True
    }

@pytest.fixture
def mock_auth_service():
    """Mock authentication service"""
    with patch('app.AdobeAuthService') as mock:
        mock.get_access_token.return_value = "mock_token"
        mock._is_token_valid.return_value = True
        yield mock

@pytest.fixture
def mock_property_service():
    """Mock property service"""
    with patch('app.AdobePropertyService') as mock:
        mock.create_property.return_value = {
            "id": "mock_property_id",
            "name": "Mock Property",
            "success": True
        }
        yield mock

@pytest.fixture
def mock_extension_service():
    """Mock extension service"""
    with patch('app.AdobeExtensionService') as mock:
        mock.create_extension.return_value = {
            "extension_name": "Mock Extension",
            "extension_id": "mock_extension_id",
            "success": True
        }
        yield mock

# Import sessionmaker
from sqlalchemy.orm import sessionmaker 
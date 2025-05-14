# test_api.py
from fastapi.testclient import TestClient
from main import app, ProjectDB, SessionLocal
import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Create a test database in memory
SQLALCHEMY_DATABASE_URL = "sqlite://"  # In-memory SQLite database
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create the test database and override dependencies
from main import Base, get_db

Base.metadata.create_all(bind=engine)

# Override the dependency to use our test database
def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_data():
    # Clear the database and add test data before each test
    db = TestingSessionLocal()
    db.query(ProjectDB).delete()
    
    test_project = ProjectDB(
        title='Test Project',
        owner='Ganesh',
        created_date=datetime(2025, 5, 13),
        xdr_status=30,
        tagxpert_status=45,
        project_type='test'
    )
    db.add(test_project)
    db.commit()
    db.close()

def test_get_projects():
    response = client.get("/api/projects")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["projects"][0]["title"] == "Test Project"

def test_get_project():
    response = client.get("/api/projects/1")
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Test Project"

def test_get_nonexistent_project():
    response = client.get("/api/projects/999")
    assert response.status_code == 404

def test_create_project():
    new_project = {
        "title": "New Test Project",
        "owner": "Ganesh",
        "xdr_status": 70,
        "tagxpert_status": 80,
        "project_type": "development"
    }
    
    response = client.post("/api/projects", json=new_project)
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "New Test Project"
    
    # Check if the project was added
    response = client.get("/api/projects")
    data = response.json()
    assert data["count"] == 2

def test_update_project():
    update_data = {
        "title": "Updated Project",
        "xdr_status": 90
    }
    
    response = client.put("/api/projects/1", json=update_data)
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Updated Project"
    assert data["xdr_status"] == 90

def test_delete_project():
    response = client.delete("/api/projects/1")
    assert response.status_code == 200
    assert response.json()["message"] == "Project deleted successfully"
    
    # Verify it's gone
    response = client.get("/api/projects/1")
    assert response.status_code == 404

if __name__ == "__main__":
    pytest.main()
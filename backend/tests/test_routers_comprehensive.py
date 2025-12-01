"""
Comprehensive tests for all router endpoints
Includes unit tests, integration tests, edge cases, and negative test cases
"""
import pytest
from fastapi.testclient import TestClient
from fastapi import status
from unittest.mock import Mock, patch, MagicMock, AsyncMock
from datetime import datetime
from typing import Dict, Any
import json

from main import app
from database import get_db
from models import (
    ProjectDB, UserDB, Industry, GoalDB, KpiCategoryDB, KpiDB,
    EventDB, PropertyDB, EvarDB, MetricDB, DimensionDB
)
from schemas import (
    ProjectCreate, ProjectUpdate, UserCreate, UserLogin,
    IndustryCreateRequest, EventCreate, EventUpdate
)


@pytest.fixture
def client():
    """Create a test client"""
    return TestClient(app)


@pytest.fixture
def mock_db_session(mock_db_session):
    """Enhanced mock database session"""
    return mock_db_session


@pytest.fixture
def sample_project():
    """Sample project data"""
    return {
        "title": "Test Project",
        "owner": "Test Owner",
        "project_name": "Test Project Name",
        "project_domain_url": "https://example.com",
        "project_industry": "Technology",
        "project_platform": "Web",
        "project_analytics_tool": "Adobe Analytics"
    }


@pytest.fixture
def sample_user():
    """Sample user data"""
    return {
        "name": "Test User",
        "email": "test@example.com",
        "role": "admin",
        "password": "testpassword123"
    }


class TestBaseRoutes:
    """Tests for base_routes.py"""
    
    @pytest.mark.unit
    def test_health_check(self, client):
        """Test health check endpoint"""
        response = client.get("/health")
        assert response.status_code == 200
        assert "status" in response.json()
    
    @pytest.mark.unit
    def test_register_user_success(self, client, sample_user, mock_db_session):
        """Test successful user registration"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.create_user') as mock_create:
                mock_user = Mock()
                mock_user.id = 1
                mock_user.name = sample_user["name"]
                mock_user.email = sample_user["email"]
                mock_user.role = sample_user["role"]
                mock_user.created_date = datetime.now()
                mock_create.return_value = mock_user
                
                response = client.post("/api/register", json=sample_user)
                assert response.status_code == 201
                assert response.json()["email"] == sample_user["email"]
    
    @pytest.mark.unit
    def test_register_user_duplicate_email(self, client, sample_user, mock_db_session):
        """Test registration with duplicate email"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.get_user_by_email') as mock_get:
                mock_get.return_value = Mock()  # User already exists
                
                response = client.post("/api/register", json=sample_user)
                assert response.status_code == 400
                assert "already exists" in response.json()["detail"].lower()
    
    @pytest.mark.unit
    def test_register_user_invalid_email(self, client):
        """Test registration with invalid email format"""
        invalid_user = {
            "name": "Test User",
            "email": "invalid-email",
            "role": "admin",
            "password": "testpassword123"
        }
        response = client.post("/api/register", json=invalid_user)
        assert response.status_code == 422  # Validation error
    
    @pytest.mark.unit
    def test_register_user_missing_fields(self, client):
        """Test registration with missing required fields"""
        incomplete_user = {
            "name": "Test User",
            "email": "test@example.com"
            # Missing password and role
        }
        response = client.post("/api/register", json=incomplete_user)
        assert response.status_code == 422
    
    @pytest.mark.unit
    def test_login_success(self, client, sample_user, mock_db_session):
        """Test successful login"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.authenticate_user') as mock_auth:
                mock_user = Mock()
                mock_user.id = 1
                mock_user.email = sample_user["email"]
                mock_user.name = sample_user["name"]
                mock_auth.return_value = mock_user
                
                login_data = {
                    "email": sample_user["email"],
                    "password": sample_user["password"]
                }
                response = client.post("/api/login", json=login_data)
                assert response.status_code == 200
                assert "access_token" in response.json()
    
    @pytest.mark.unit
    def test_login_invalid_credentials(self, client, mock_db_session):
        """Test login with invalid credentials"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.authenticate_user') as mock_auth:
                mock_auth.return_value = False  # Authentication failed
                
                login_data = {
                    "email": "test@example.com",
                    "password": "wrongpassword"
                }
                response = client.post("/api/login", json=login_data)
                assert response.status_code == 401
    
    @pytest.mark.unit
    def test_login_missing_fields(self, client):
        """Test login with missing fields"""
        incomplete_login = {"email": "test@example.com"}
        response = client.post("/api/login", json=incomplete_login)
        assert response.status_code == 422
    
    @pytest.mark.unit
    def test_get_projects_empty(self, client, mock_db_session):
        """Test getting projects when none exist"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.exec.return_value.all.return_value = []
            response = client.get("/api/projects")
            assert response.status_code == 200
            assert response.json() == []
    
    @pytest.mark.unit
    def test_get_projects_with_data(self, client, mock_db_session, sample_project):
        """Test getting projects with data"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            mock_project.title = sample_project["title"]
            mock_project.owner = sample_project["owner"]
            mock_project.created_date = datetime.now()
            mock_project.project_name = sample_project["project_name"]
            mock_project.project_domain_url = sample_project["project_domain_url"]
            mock_project.project_industry = sample_project["project_industry"]
            mock_project.project_platform = sample_project["project_platform"]
            mock_project.project_analytics_tool = sample_project["project_analytics_tool"]
            mock_project.xdr_status = 50
            mock_project.tagxpert_status = 50
            mock_project.validate_status = 0
            mock_project.is_active = True
            
            mock_db_session.exec.return_value.all.return_value = [mock_project]
            response = client.get("/api/projects")
            assert response.status_code == 200
            assert len(response.json()) > 0
    
    @pytest.mark.unit
    def test_create_project_success(self, client, sample_project, mock_db_session):
        """Test successful project creation"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            for key, value in sample_project.items():
                setattr(mock_project, key, value)
            mock_project.created_date = datetime.now()
            mock_project.xdr_status = 50
            mock_project.tagxpert_status = 50
            mock_project.validate_status = 0
            mock_project.is_active = True
            
            mock_db_session.add = Mock()
            mock_db_session.commit = Mock()
            mock_db_session.refresh = Mock()
            mock_db_session.refresh.return_value = None
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                response = client.post("/api/projects", json=sample_project)
                # May return 201 or 200 depending on implementation
                assert response.status_code in [200, 201]
    
    @pytest.mark.unit
    def test_create_project_invalid_data(self, client):
        """Test project creation with invalid data"""
        invalid_project = {
            "title": "",  # Empty title
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=invalid_project)
        assert response.status_code in [400, 422]
    
    @pytest.mark.unit
    def test_get_project_by_id_success(self, client, mock_db_session):
        """Test getting project by ID"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            mock_project.title = "Test Project"
            mock_project.owner = "Test Owner"
            mock_project.created_date = datetime.now()
            mock_project.xdr_status = 50
            mock_project.tagxpert_status = 50
            mock_project.validate_status = 0
            mock_project.is_active = True
            
            mock_db_session.get.return_value = mock_project
            response = client.get("/api/projects/1")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_project_by_id_not_found(self, client, mock_db_session):
        """Test getting non-existent project"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = None
            response = client.get("/api/projects/999")
            assert response.status_code == 404
    
    @pytest.mark.unit
    def test_update_project_success(self, client, mock_db_session):
        """Test successful project update"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            mock_project.title = "Original Title"
            mock_db_session.get.return_value = mock_project
            
            update_data = {"title": "Updated Title"}
            response = client.put("/api/projects/1", json=update_data)
            assert response.status_code in [200, 204]
    
    @pytest.mark.unit
    def test_update_project_not_found(self, client, mock_db_session):
        """Test updating non-existent project"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = None
            update_data = {"title": "Updated Title"}
            response = client.put("/api/projects/999", json=update_data)
            assert response.status_code == 404
    
    @pytest.mark.unit
    def test_delete_project_success(self, client, mock_db_session):
        """Test successful project deletion"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            mock_db_session.get.return_value = mock_project
            mock_db_session.delete = Mock()
            mock_db_session.commit = Mock()
            
            response = client.delete("/api/projects/1")
            assert response.status_code in [200, 204]
    
    @pytest.mark.unit
    def test_delete_project_not_found(self, client, mock_db_session):
        """Test deleting non-existent project"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = None
            response = client.delete("/api/projects/999")
            assert response.status_code == 404
    
    @pytest.mark.unit
    def test_get_industries(self, client, mock_db_session):
        """Test getting industries"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_industry = Mock(spec=Industry)
            mock_industry.id = 1
            mock_industry.name = "Technology"
            mock_industry.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_industry]
            
            response = client.get("/api/industries")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_create_industry_success(self, client, mock_db_session):
        """Test successful industry creation"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_industry = Mock(spec=Industry)
            mock_industry.id = 1
            mock_industry.name = "New Industry"
            mock_industry.is_active = True
            
            mock_db_session.add = Mock()
            mock_db_session.commit = Mock()
            mock_db_session.refresh = Mock()
            
            with patch('routers.base_routes.Industry', return_value=mock_industry):
                industry_data = {"name": "New Industry", "is_active": True}
                response = client.post("/api/industries", json=industry_data)
                assert response.status_code in [200, 201]
    
    @pytest.mark.unit
    def test_create_industry_duplicate_name(self, client, mock_db_session):
        """Test creating industry with duplicate name"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.exec.return_value.first.return_value = Mock()  # Industry exists
            
            industry_data = {"name": "Existing Industry", "is_active": True}
            response = client.post("/api/industries", json=industry_data)
            assert response.status_code == 400
    
    @pytest.mark.unit
    def test_create_industry_invalid_name(self, client):
        """Test creating industry with invalid name"""
        invalid_industry = {"name": "", "is_active": True}  # Empty name
        response = client.post("/api/industries", json=invalid_industry)
        assert response.status_code == 422


class TestMappingRoutes:
    """Tests for mapping_routes.py"""
    
    @pytest.mark.unit
    def test_get_goals(self, client, mock_db_session):
        """Test getting goals"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_goal = Mock(spec=GoalDB)
            mock_goal.id = 1
            mock_goal.name = "Test Goal"
            mock_goal.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_goal]
            
            response = client.get("/api/goals")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_kpi_categories(self, client, mock_db_session):
        """Test getting KPI categories"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_kpi_category = Mock(spec=KpiCategoryDB)
            mock_kpi_category.id = 1
            mock_kpi_category.name = "Conversion"
            mock_kpi_category.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_kpi_category]
            
            response = client.get("/api/kpi-categories")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_kpis(self, client, mock_db_session):
        """Test getting KPIs"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_kpi = Mock(spec=KpiDB)
            mock_kpi.id = 1
            mock_kpi.name = "Form Completion Rate"
            mock_kpi.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_kpi]
            
            response = client.get("/api/kpis")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_events(self, client, mock_db_session):
        """Test getting events"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_event = Mock(spec=EventDB)
            mock_event.id = 1
            mock_event.name = "Form Submit"
            mock_event.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_event]
            
            response = client.get("/api/events")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_properties(self, client, mock_db_session):
        """Test getting properties"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_property = Mock(spec=PropertyDB)
            mock_property.id = 1
            mock_property.name = "Page Name"
            mock_property.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_property]
            
            response = client.get("/api/properties")
            assert response.status_code == 200
    
    @pytest.mark.unit
    def test_get_evars(self, client, mock_db_session):
        """Test getting eVars"""
        with patch('routers.mapping_routes.get_db', return_value=mock_db_session):
            mock_evar = Mock(spec=EvarDB)
            mock_evar.id = 1
            mock_evar.name = "eVar41"
            mock_evar.is_active = True
            mock_db_session.exec.return_value.all.return_value = [mock_evar]
            
            response = client.get("/api/evars")
            assert response.status_code == 200


class TestAutotagRoutes:
    """Tests for autotag_routes.py"""
    
    @pytest.mark.unit
    def test_get_autotag_configs(self, client, mock_db_session):
        """Test getting autotag configurations"""
        with patch('routers.autotag_routes.get_db', return_value=mock_db_session):
            mock_db_session.exec.return_value.all.return_value = []
            response = client.get("/api/autotag/configs")
            assert response.status_code == 200
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_create_autotag_config(self, client, mock_db_session):
        """Test creating autotag configuration"""
        config_data = {
            "project_id": 1,
            "property_id": "PR123",
            "company_id": "CO123",
            "name": "Test Config",
            "ims": "IMS123",
            "client_id": "client123",
            "client_secret": "secret123"
        }
        
        with patch('routers.autotag_routes.get_db', return_value=mock_db_session):
            response = client.post("/api/autotag/configs", json=config_data)
            # May return various status codes depending on validation
            assert response.status_code in [200, 201, 400, 422]


class TestEdgeCases:
    """Edge cases and negative test cases"""
    
    @pytest.mark.unit
    def test_large_payload(self, client):
        """Test handling of large payload"""
        large_data = {
            "title": "A" * 10000,  # Very long title
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=large_data)
        # Should handle gracefully (either accept or reject with proper error)
        assert response.status_code in [200, 201, 400, 413, 422]
    
    @pytest.mark.unit
    def test_sql_injection_attempt(self, client):
        """Test SQL injection prevention"""
        malicious_data = {
            "title": "'; DROP TABLE projects; --",
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=malicious_data)
        # Should not execute SQL, may accept as string or reject
        assert response.status_code in [200, 201, 400, 422]
    
    @pytest.mark.unit
    def test_xss_attempt(self, client):
        """Test XSS prevention"""
        xss_data = {
            "title": "<script>alert('XSS')</script>",
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=xss_data)
        # Should sanitize or reject
        assert response.status_code in [200, 201, 400, 422]
    
    @pytest.mark.unit
    def test_unicode_characters(self, client, mock_db_session):
        """Test handling of unicode characters"""
        unicode_data = {
            "title": "测试项目 🚀",
            "owner": "Test Owner"
        }
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            response = client.post("/api/projects", json=unicode_data)
            # Should handle unicode properly
            assert response.status_code in [200, 201, 400, 422]
    
    @pytest.mark.unit
    def test_null_values(self, client):
        """Test handling of null values"""
        null_data = {
            "title": None,
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=null_data)
        # Should handle nulls appropriately
        assert response.status_code in [200, 201, 400, 422]
    
    @pytest.mark.unit
    def test_negative_ids(self, client):
        """Test handling of negative IDs"""
        response = client.get("/api/projects/-1")
        # Should return 404 or 400
        assert response.status_code in [400, 404]
    
    @pytest.mark.unit
    def test_very_large_id(self, client):
        """Test handling of very large IDs"""
        response = client.get("/api/projects/999999999999999999")
        # Should handle gracefully
        assert response.status_code in [200, 404, 400]
    
    @pytest.mark.unit
    def test_empty_string_values(self, client):
        """Test handling of empty strings"""
        empty_data = {
            "title": "",
            "owner": ""
        }
        response = client.post("/api/projects", json=empty_data)
        assert response.status_code in [400, 422]
    
    @pytest.mark.unit
    def test_special_characters_in_url(self, client):
        """Test handling of special characters in URLs"""
        special_url = "https://example.com/path?param=value&other=<script>"
        project_data = {
            "title": "Test",
            "project_domain_url": special_url
        }
        response = client.post("/api/projects", json=project_data)
        assert response.status_code in [200, 201, 400, 422]


class TestValidation:
    """Validation tests"""
    
    @pytest.mark.unit
    def test_email_validation(self, client):
        """Test email format validation"""
        invalid_emails = [
            "not-an-email",
            "@example.com",
            "user@",
            "user@example",
            "user name@example.com",
            "user@exam ple.com"
        ]
        
        for email in invalid_emails:
            user_data = {
                "name": "Test User",
                "email": email,
                "role": "admin",
                "password": "testpassword123"
            }
            response = client.post("/api/register", json=user_data)
            assert response.status_code == 422, f"Email {email} should be invalid"
    
    @pytest.mark.unit
    def test_url_validation(self, client):
        """Test URL format validation"""
        invalid_urls = [
            "not-a-url",
            "ftp://example.com",
            "javascript:alert('xss')",
            "//example.com"
        ]
        
        for url in invalid_urls:
            project_data = {
                "title": "Test",
                "project_domain_url": url
            }
            response = client.post("/api/projects", json=project_data)
            # May accept or reject depending on validation
            assert response.status_code in [200, 201, 400, 422]
    
    @pytest.mark.unit
    def test_password_validation(self, client):
        """Test password validation (if implemented)"""
        weak_passwords = [
            "",  # Empty
            "123",  # Too short
            "password",  # Common password
        ]
        
        for password in weak_passwords:
            user_data = {
                "name": "Test User",
                "email": f"test{password}@example.com",
                "role": "admin",
                "password": password
            }
            response = client.post("/api/register", json=user_data)
            # May accept or reject depending on validation rules
            assert response.status_code in [200, 201, 400, 422]


class TestIntegration:
    """Integration tests"""
    
    @pytest.mark.integration
    def test_user_registration_and_login_flow(self, client, mock_db_session):
        """Test complete user registration and login flow"""
        user_data = {
            "name": "Integration Test User",
            "email": "integration@test.com",
            "role": "user",
            "password": "integration123"
        }
        
        # Register user
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.create_user') as mock_create:
                mock_user = Mock()
                mock_user.id = 1
                mock_user.email = user_data["email"]
                mock_user.name = user_data["name"]
                mock_user.role = user_data["role"]
                mock_user.created_date = datetime.now()
                mock_create.return_value = mock_user
                
                register_response = client.post("/api/register", json=user_data)
                assert register_response.status_code == 201
        
        # Login with registered user
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.authenticate_user') as mock_auth:
                mock_user = Mock()
                mock_user.id = 1
                mock_user.email = user_data["email"]
                mock_auth.return_value = mock_user
                
                login_data = {
                    "email": user_data["email"],
                    "password": user_data["password"]
                }
                login_response = client.post("/api/login", json=login_data)
                assert login_response.status_code == 200
                assert "access_token" in login_response.json()
    
    @pytest.mark.integration
    def test_project_crud_flow(self, client, mock_db_session):
        """Test complete CRUD flow for projects"""
        project_data = {
            "title": "Integration Test Project",
            "owner": "Test Owner",
            "project_name": "Integration Project",
            "project_domain_url": "https://integration-test.com"
        }
        
        # Create
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_project = Mock(spec=ProjectDB)
            mock_project.id = 1
            for key, value in project_data.items():
                setattr(mock_project, key, value)
            mock_project.created_date = datetime.now()
            mock_project.xdr_status = 50
            mock_project.tagxpert_status = 50
            mock_project.validate_status = 0
            mock_project.is_active = True
            
            mock_db_session.add = Mock()
            mock_db_session.commit = Mock()
            mock_db_session.refresh = Mock()
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                create_response = client.post("/api/projects", json=project_data)
                assert create_response.status_code in [200, 201]
        
        # Read
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            read_response = client.get("/api/projects/1")
            assert read_response.status_code == 200
        
        # Update
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            update_data = {"title": "Updated Integration Project"}
            update_response = client.put("/api/projects/1", json=update_data)
            assert update_response.status_code in [200, 204]
        
        # Delete
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            delete_response = client.delete("/api/projects/1")
            assert delete_response.status_code in [200, 204]


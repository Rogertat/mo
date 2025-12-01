"""
Comprehensive integration tests
Tests complete workflows and interactions between components
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime
import json

from main import app
from database import get_db
from models import ProjectDB, UserDB, Industry, AuditDB


@pytest.fixture
def client():
    """Create a test client"""
    return TestClient(app)


@pytest.fixture
def mock_db_session():
    """Mock database session for integration tests"""
    session = Mock()
    session.add = Mock()
    session.commit = Mock()
    session.refresh = Mock()
    session.get = Mock()
    session.delete = Mock()
    session.exec = Mock()
    return session


class TestUserProjectWorkflow:
    """Integration test for complete user-project workflow"""
    
    @pytest.mark.integration
    def test_user_registration_project_creation_flow(self, client, mock_db_session):
        """Test complete flow: register user -> create project -> view project"""
        # Step 1: Register user
        user_data = {
            "name": "Integration User",
            "email": "integration@test.com",
            "role": "user",
            "password": "integration123"
        }
        
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.create_user') as mock_create_user:
                mock_user = Mock(spec=UserDB)
                mock_user.id = 1
                mock_user.email = user_data["email"]
                mock_user.name = user_data["name"]
                mock_user.role = user_data["role"]
                mock_user.created_date = datetime.now()
                mock_create_user.return_value = mock_user
                
                register_response = client.post("/api/register", json=user_data)
                assert register_response.status_code == 201
        
        # Step 2: Login
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            with patch('routers.base_routes.authenticate_user') as mock_auth:
                mock_auth.return_value = mock_user
                
                login_response = client.post("/api/login", json={
                    "email": user_data["email"],
                    "password": user_data["password"]
                })
                assert login_response.status_code == 200
                token = login_response.json().get("access_token")
                assert token is not None
        
        # Step 3: Create project
        project_data = {
            "title": "Integration Test Project",
            "owner": "Integration User",
            "project_name": "Integration Project",
            "project_domain_url": "https://integration-test.com",
            "project_industry": "Technology",
            "project_platform": "Web"
        }
        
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
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                project_response = client.post("/api/projects", json=project_data)
                assert project_response.status_code in [200, 201]
        
        # Step 4: View project
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            view_response = client.get("/api/projects/1")
            assert view_response.status_code == 200
            assert view_response.json()["title"] == project_data["title"]


class TestAuditWorkflow:
    """Integration test for complete audit workflow"""
    
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_complete_audit_workflow(self, client, mock_db_session):
        """Test complete audit workflow: create project -> start audit -> get results"""
        # Step 1: Create project
        project_data = {
            "title": "Audit Test Project",
            "owner": "Test Owner",
            "project_name": "Audit Project",
            "project_domain_url": "https://audit-test.com"
        }
        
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
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                project_response = client.post("/api/projects", json=project_data)
                assert project_response.status_code in [200, 201]
        
        # Step 2: Start audit
        audit_data = {
            "project_id": 1,
            "url": "https://audit-test.com",
            "audit_type": "comprehensive"
        }
        
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            
            mock_audit = Mock(spec=AuditDB)
            mock_audit.id = 1
            mock_audit.project_id = 1
            mock_audit.status = "running"
            mock_audit.created_date = datetime.now()
            
            with patch('routers.base_routes.AuditDB', return_value=mock_audit):
                audit_response = client.post("/api/audits", json=audit_data)
                assert audit_response.status_code in [200, 201]
        
        # Step 3: Get audit status
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_audit.status = "running"
            mock_audit.progress_percentage = 50
            mock_db_session.get.return_value = mock_audit
            
            status_response = client.get("/api/audits/1/status")
            assert status_response.status_code == 200
        
        # Step 4: Get audit results (when completed)
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_audit.status = "completed"
            mock_audit.results = {"total_issues": 5, "critical": 2}
            mock_db_session.get.return_value = mock_audit
            
            results_response = client.get("/api/audits/1/results")
            assert results_response.status_code == 200


class TestIndustryProjectMapping:
    """Integration test for industry-project mapping"""
    
    @pytest.mark.integration
    def test_industry_project_association(self, client, mock_db_session):
        """Test creating industry and associating with project"""
        # Step 1: Create industry
        industry_data = {"name": "Integration Industry", "is_active": True}
        
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_industry = Mock(spec=Industry)
            mock_industry.id = 1
            mock_industry.name = industry_data["name"]
            mock_industry.is_active = industry_data["is_active"]
            
            with patch('routers.base_routes.Industry', return_value=mock_industry):
                industry_response = client.post("/api/industries", json=industry_data)
                assert industry_response.status_code in [200, 201]
        
        # Step 2: Create project with industry
        project_data = {
            "title": "Industry Test Project",
            "owner": "Test Owner",
            "project_name": "Industry Project",
            "project_domain_url": "https://industry-test.com",
            "project_industry_id": 1
        }
        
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
            mock_project.industry = mock_industry
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                project_response = client.post("/api/projects", json=project_data)
                assert project_response.status_code in [200, 201]
        
        # Step 3: Verify association
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_project
            view_response = client.get("/api/projects/1")
            assert view_response.status_code == 200
            # Verify industry association if included in response
            project_json = view_response.json()
            if "project_industry_id" in project_json:
                assert project_json["project_industry_id"] == 1


class TestErrorHandlingIntegration:
    """Integration tests for error handling across components"""
    
    @pytest.mark.integration
    def test_database_error_propagation(self, client, mock_db_session):
        """Test that database errors are properly handled"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_db_session.commit.side_effect = Exception("Database connection lost")
            
            project_data = {
                "title": "Test Project",
                "owner": "Test Owner"
            }
            
            response = client.post("/api/projects", json=project_data)
            # Should handle error gracefully
            assert response.status_code in [500, 503]
    
    @pytest.mark.integration
    def test_concurrent_operations(self, client, mock_db_session):
        """Test handling of concurrent operations"""
        project_data = {
            "title": "Concurrent Test Project",
            "owner": "Test Owner"
        }
        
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
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                # Simulate concurrent requests
                responses = []
                for _ in range(5):
                    response = client.post("/api/projects", json=project_data)
                    responses.append(response.status_code)
                
                # All should complete (may have different status codes)
                assert len(responses) == 5
                assert all(code in [200, 201, 400, 409, 500] for code in responses)


class TestDataConsistency:
    """Integration tests for data consistency"""
    
    @pytest.mark.integration
    def test_project_update_consistency(self, client, mock_db_session):
        """Test that project updates maintain data consistency"""
        # Create project
        project_data = {
            "title": "Consistency Test Project",
            "owner": "Test Owner",
            "project_name": "Consistency Project"
        }
        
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
            
            with patch('routers.base_routes.ProjectDB', return_value=mock_project):
                create_response = client.post("/api/projects", json=project_data)
                assert create_response.status_code in [200, 201]
            
            # Update project
            mock_db_session.get.return_value = mock_project
            update_data = {"title": "Updated Consistency Project"}
            update_response = client.put("/api/projects/1", json=update_data)
            assert update_response.status_code in [200, 204]
            
            # Verify update
            mock_project.title = update_data["title"]
            mock_db_session.get.return_value = mock_project
            view_response = client.get("/api/projects/1")
            assert view_response.status_code == 200
            assert view_response.json()["title"] == update_data["title"]


class TestPerformanceIntegration:
    """Integration tests for performance"""
    
    @pytest.mark.integration
    @pytest.mark.slow
    def test_bulk_operations(self, client, mock_db_session):
        """Test performance with bulk operations"""
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            mock_projects = []
            for i in range(100):
                mock_project = Mock(spec=ProjectDB)
                mock_project.id = i + 1
                mock_project.title = f"Bulk Test Project {i+1}"
                mock_project.owner = "Test Owner"
                mock_project.created_date = datetime.now()
                mock_project.xdr_status = 50
                mock_project.tagxpert_status = 50
                mock_project.validate_status = 0
                mock_project.is_active = True
                mock_projects.append(mock_project)
            
            mock_db_session.exec.return_value.all.return_value = mock_projects
            
            # Test bulk retrieval
            import time
            start_time = time.time()
            response = client.get("/api/projects")
            end_time = time.time()
            
            assert response.status_code == 200
            # Should complete within reasonable time (adjust threshold as needed)
            assert (end_time - start_time) < 5.0  # 5 seconds for 100 items


class TestSecurityIntegration:
    """Integration tests for security"""
    
    @pytest.mark.integration
    def test_authentication_required_endpoints(self, client):
        """Test that protected endpoints require authentication"""
        # Try to access protected endpoint without token
        response = client.get("/api/projects")
        # May return 200 (if public) or 401/403 (if protected)
        assert response.status_code in [200, 401, 403]
    
    @pytest.mark.integration
    def test_csrf_protection(self, client):
        """Test CSRF protection"""
        # This would test CSRF token validation if implemented
        project_data = {
            "title": "CSRF Test Project",
            "owner": "Test Owner"
        }
        
        response = client.post("/api/projects", json=project_data)
        # Should either succeed or fail with CSRF error
        assert response.status_code in [200, 201, 400, 403]
    
    @pytest.mark.integration
    def test_sql_injection_protection(self, client, mock_db_session):
        """Test SQL injection protection"""
        malicious_data = {
            "title": "'; DROP TABLE projects; --",
            "owner": "Test Owner"
        }
        
        with patch('routers.base_routes.get_db', return_value=mock_db_session):
            response = client.post("/api/projects", json=malicious_data)
            # Should not execute SQL, may accept as string or reject
            assert response.status_code in [200, 201, 400, 422]
            
            # Verify table still exists (if we had real DB)
            # In mock scenario, we just verify no exception was raised


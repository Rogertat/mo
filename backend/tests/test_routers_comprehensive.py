"""
Comprehensive tests for all router endpoints
Includes unit tests, integration tests, edge cases, and negative test cases

Updated to match the current API surface:
- Most routes now require a bearer token (`jwt_auth.get_current_user`); tests
  override that dependency with a fake admin user instead of minting tokens.
- The DB dependencies (`get_db` / `get_db_readonly`) are overridden with a mock
  session so no test ever touches the live shared MySQL instance.
- Route/path/status changes: /api/register returns 200 (not 201),
  GET /api/projects returns {count, projects}, /api/properties moved to
  /api/props, autotag configs live at /api/autotag/.
"""
import pytest
from fastapi.testclient import TestClient
from fastapi import status
from unittest.mock import Mock, patch, MagicMock, AsyncMock
from datetime import datetime
from typing import Dict, Any
import json

from main import app
from database import get_db, get_db_readonly
from middleware.jwt_auth import get_current_user
from models import (
    ProjectDB, UserDB, Industry, GoalDB, KpiCategoryDB, KpiDB,
    EventDB, PropertyDB, EvarDB, MetricDB, DimensionDB
)
from models import (
    ProjectCreate, ProjectUpdate, UserCreate, UserLogin,
    IndustryCreateRequest, EventCreate, EventUpdate
)


@pytest.fixture
def fake_admin_user():
    """A real UserDB instance used to satisfy the get_current_user dependency."""
    return UserDB(
        id=1,
        name="Test Admin",
        email="admin@test.com",
        role="admin",
        hashed_password="not-a-real-hash",
        is_active=True,
    )


@pytest.fixture
def mock_db_session(mock_db_session):
    """Enhanced mock database session with safe defaults for router code paths.

    Defaults: SELECTs return no rows, session.get returns None, legacy
    session.query chains return empty lists, and refresh() assigns an id so
    routes that build responses from refreshed objects don't fail response
    validation. Individual tests override these as needed.
    """
    exec_result = MagicMock()
    exec_result.all.return_value = []
    exec_result.first.return_value = None
    exec_result.one_or_none.return_value = None
    exec_result.scalar.return_value = None
    exec_result.fetchall.return_value = []
    mock_db_session.exec = Mock(return_value=exec_result)
    mock_db_session.execute = Mock(return_value=exec_result)

    query_result = MagicMock()
    query_result.filter.return_value = query_result
    query_result.filter_by.return_value = query_result
    query_result.where.return_value = query_result
    query_result.order_by.return_value = query_result
    query_result.all.return_value = []
    query_result.first.return_value = None
    query_result.count.return_value = 0
    mock_db_session.query = Mock(return_value=query_result)

    mock_db_session.get = Mock(return_value=None)
    mock_db_session.flush = Mock()

    def _fake_refresh(obj, *args, **kwargs):
        if getattr(obj, "id", None) is None:
            try:
                obj.id = 1
            except Exception:
                pass

    mock_db_session.refresh = Mock(side_effect=_fake_refresh)
    return mock_db_session


@pytest.fixture
def client(fake_admin_user, mock_db_session):
    """Test client with auth + DB dependency overrides (no live DB, no tokens)."""
    app.dependency_overrides[get_current_user] = lambda: fake_admin_user
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_db_readonly] = lambda: mock_db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_db_readonly, None)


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


def make_user_db(user_data: Dict[str, Any], user_id: int = 1) -> UserDB:
    """Build a real UserDB instance (JSON-serializable via response models)."""
    return UserDB(
        id=user_id,
        name=user_data["name"],
        email=user_data["email"],
        role=user_data.get("role", "admin"),
        hashed_password="hashed-for-tests",
        is_active=True,
    )


def make_project_db(project_data: Dict[str, Any], project_id: int = 1) -> ProjectDB:
    """Build a real ProjectDB instance so response formatting works."""
    return ProjectDB(
        id=project_id,
        title=project_data.get("title", "Test Project"),
        owner=project_data.get("owner", "Test Owner"),
        project_name=project_data.get("project_name"),
        project_domain_url=project_data.get("project_domain_url"),
        project_industry=project_data.get("project_industry"),
        project_platform=project_data.get("project_platform"),
        project_analytics_tool=project_data.get("project_analytics_tool"),
        xdr_status=50,
        tagxpert_status=50,
        validate_status=0,
        is_active=True,
    )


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
        """Test successful user registration (admin-only endpoint, returns 200)"""
        with patch('controllers.base_controller.create_user') as mock_create:
            mock_create.return_value = make_user_db(sample_user)

            response = client.post("/api/register", json=sample_user)
            assert response.status_code == 200
            assert response.json()["email"] == sample_user["email"]

    @pytest.mark.unit
    def test_register_user_duplicate_email(self, client, sample_user, mock_db_session):
        """Test registration with duplicate email"""
        # An active user with this email already exists in the DB
        mock_db_session.exec.return_value.first.return_value = make_user_db(
            sample_user, user_id=2
        )

        response = client.post("/api/register", json=sample_user)
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()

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
            # Missing password
        }
        response = client.post("/api/register", json=incomplete_user)
        assert response.status_code == 422

    @pytest.mark.unit
    def test_login_success(self, client, sample_user, mock_db_session):
        """Test successful login"""
        with patch('controllers.base_controller.authenticate_user') as mock_auth:
            mock_auth.return_value = make_user_db(sample_user)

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
        with patch('controllers.base_controller.authenticate_user') as mock_auth:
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
        mock_db_session.exec.return_value.all.return_value = []
        response = client.get("/api/projects")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 0
        assert body["projects"] == []

    @pytest.mark.unit
    def test_get_projects_with_data(self, client, mock_db_session, sample_project):
        """Test getting projects with data"""
        mock_project = make_project_db(sample_project)
        mock_db_session.exec.return_value.all.return_value = [mock_project]

        response = client.get("/api/projects")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == 1
        assert len(body["projects"]) > 0
        assert body["projects"][0]["title"] == sample_project["title"]

    @pytest.mark.unit
    def test_create_project_success(self, client, sample_project, mock_db_session):
        """Test successful project creation"""
        response = client.post("/api/projects", json=sample_project)
        assert response.status_code in [200, 201]
        assert response.json()["title"] == sample_project["title"]

    @pytest.mark.unit
    def test_create_project_invalid_data(self, client):
        """Test project creation with invalid data (missing required title)"""
        invalid_project = {
            # "title" is required by ProjectCreate and omitted here
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=invalid_project)
        assert response.status_code == 422

    @pytest.mark.unit
    def test_get_project_by_id_success(self, client, mock_db_session):
        """Test getting project by ID"""
        mock_db_session.get.return_value = make_project_db(
            {"title": "Test Project", "owner": "Test Owner"}
        )
        response = client.get("/api/projects/1")
        assert response.status_code == 200
        assert response.json()["id"] == 1

    @pytest.mark.unit
    def test_get_project_by_id_not_found(self, client, mock_db_session):
        """Test getting non-existent project"""
        mock_db_session.get.return_value = None
        response = client.get("/api/projects/999")
        assert response.status_code == 404

    @pytest.mark.unit
    def test_update_project_success(self, client, mock_db_session):
        """Test successful project update"""
        mock_db_session.get.return_value = make_project_db(
            {"title": "Original Title", "owner": "Test Owner"}
        )

        update_data = {"title": "Updated Title"}
        response = client.put("/api/projects/1", json=update_data)
        assert response.status_code in [200, 204]
        assert response.json()["title"] == "Updated Title"

    @pytest.mark.unit
    def test_update_project_not_found(self, client, mock_db_session):
        """Test updating non-existent project"""
        mock_db_session.get.return_value = None
        update_data = {"title": "Updated Title"}
        response = client.put("/api/projects/999", json=update_data)
        assert response.status_code == 404

    @pytest.mark.unit
    def test_delete_project_success(self, client, mock_db_session):
        """Test successful project deletion"""
        mock_db_session.get.return_value = make_project_db(
            {"title": "Test Project", "owner": "Test Owner"}
        )

        response = client.delete("/api/projects/1")
        assert response.status_code in [200, 204]

    @pytest.mark.unit
    def test_delete_project_not_found(self, client, mock_db_session):
        """Test deleting non-existent project"""
        mock_db_session.get.return_value = None
        response = client.delete("/api/projects/999")
        assert response.status_code == 404

    @pytest.mark.unit
    def test_get_industries(self, client, mock_db_session):
        """Test getting industries"""
        mock_db_session.exec.return_value.all.return_value = [
            Industry(id=1, name="Technology", is_active=True)
        ]

        response = client.get("/api/industries")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_create_industry_success(self, client, mock_db_session):
        """Test successful industry creation"""
        # No duplicate exists; mocked refresh() assigns the new id
        mock_db_session.exec.return_value.first.return_value = None

        industry_data = {"name": "New Industry", "is_active": True}
        response = client.post("/api/industries", json=industry_data)
        assert response.status_code in [200, 201]
        assert response.json()["name"] == "New Industry"

    @pytest.mark.unit
    def test_create_industry_duplicate_name(self, client, mock_db_session):
        """Test creating industry with duplicate name"""
        mock_db_session.exec.return_value.first.return_value = Industry(
            id=1, name="Existing Industry", is_active=True
        )

        industry_data = {"name": "Existing Industry", "is_active": True}
        response = client.post("/api/industries", json=industry_data)
        assert response.status_code == 400

    @pytest.mark.unit
    def test_create_industry_invalid_name(self, client):
        """Test creating industry with invalid payload (missing required name)"""
        invalid_industry = {"is_active": True}  # "name" is required and omitted
        response = client.post("/api/industries", json=invalid_industry)
        assert response.status_code == 422


class TestMappingRoutes:
    """Tests for metadata list endpoints (goals/KPIs/events/props/evars)"""

    @pytest.mark.unit
    def test_get_goals(self, client, mock_db_session):
        """Test getting goals"""
        mock_db_session.exec.return_value.all.return_value = [
            GoalDB(id=1, name="Test Goal", is_active=True)
        ]

        response = client.get("/api/goals")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_get_kpi_categories(self, client, mock_db_session):
        """Test getting KPI categories"""
        mock_db_session.exec.return_value.all.return_value = [
            KpiCategoryDB(id=1, name="Conversion", is_active=True)
        ]

        response = client.get("/api/kpi-categories")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_get_kpis(self, client, mock_db_session):
        """Test getting KPIs"""
        mock_db_session.exec.return_value.all.return_value = [
            KpiDB(id=1, name="Form Completion Rate", is_active=True)
        ]

        response = client.get("/api/kpis")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_get_events(self, client, mock_db_session):
        """Test getting events"""
        mock_db_session.exec.return_value.all.return_value = [
            EventDB(id=1, name="Form Submit", is_active=True)
        ]

        response = client.get("/api/events")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_get_properties(self, client, mock_db_session):
        """Test getting properties (route moved from /api/properties to /api/props)"""
        mock_db_session.exec.return_value.all.return_value = [
            PropertyDB(id=1, name="Page Name", is_active=True)
        ]

        response = client.get("/api/props")
        assert response.status_code == 200

    @pytest.mark.unit
    def test_get_evars(self, client, mock_db_session):
        """Test getting eVars"""
        mock_db_session.exec.return_value.all.return_value = [
            EvarDB(id=1, name="eVar41", is_active=True)
        ]

        response = client.get("/api/evars")
        assert response.status_code == 200


class TestAutotagRoutes:
    """Tests for autotag_routes.py (router prefix /api/autotag)"""

    @pytest.mark.unit
    def test_get_autotag_configs(self, client, mock_db_session):
        """Test getting autotag configurations"""
        mock_db_session.exec.return_value.all.return_value = []
        response = client.get("/api/autotag/")
        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.unit
    def test_create_autotag_config(self, client, mock_db_session):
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

        # Referenced project exists; no existing config for it
        mock_db_session.get.return_value = make_project_db({"title": "Test Project"})
        mock_db_session.exec.return_value.first.return_value = None

        response = client.post("/api/autotag/", json=config_data)
        assert response.status_code in [200, 201]
        assert response.json()["property_id"] == "PR123"


class TestEdgeCases:
    """Edge cases and negative test cases"""

    @pytest.mark.unit
    def test_large_payload(self, client, mock_db_session):
        """Test handling of large payload"""
        large_data = {
            "title": "A" * 10000,  # Very long title
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=large_data)
        # Should handle gracefully (either accept or reject with proper error)
        assert response.status_code in [200, 201, 400, 413, 422]

    @pytest.mark.unit
    def test_sql_injection_attempt(self, client, mock_db_session):
        """Test SQL injection prevention"""
        malicious_data = {
            "title": "'; DROP TABLE projects; --",
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=malicious_data)
        # Should not execute SQL, may accept as string or reject
        assert response.status_code in [200, 201, 400, 422]

    @pytest.mark.unit
    def test_xss_attempt(self, client, mock_db_session):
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
        response = client.post("/api/projects", json=unicode_data)
        # Should handle unicode properly
        assert response.status_code in [200, 201, 400, 422]

    @pytest.mark.unit
    def test_null_values(self, client, mock_db_session):
        """Test handling of null values"""
        null_data = {
            "title": None,
            "owner": "Test Owner"
        }
        response = client.post("/api/projects", json=null_data)
        # title is a required string; null must be rejected by validation
        assert response.status_code == 422

    @pytest.mark.unit
    def test_negative_ids(self, client, mock_db_session):
        """Test handling of negative IDs"""
        response = client.get("/api/projects/-1")
        # Should return 404 or 400
        assert response.status_code in [400, 404]

    @pytest.mark.unit
    def test_very_large_id(self, client, mock_db_session):
        """Test handling of very large IDs"""
        response = client.get("/api/projects/999999999999999999")
        # Should handle gracefully
        assert response.status_code in [200, 404, 400]

    @pytest.mark.unit
    def test_empty_string_values(self, client, mock_db_session):
        """Test handling of empty strings"""
        empty_data = {
            "title": "",
            "owner": ""
        }
        response = client.post("/api/projects", json=empty_data)
        # Current API has no min-length validation: empty strings are accepted
        # (owner falls back to the authenticated user). Documents today's behavior.
        assert response.status_code in [200, 201]

    @pytest.mark.unit
    def test_special_characters_in_url(self, client, mock_db_session):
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
    def test_email_validation(self, client, mock_db_session):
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
    def test_url_validation(self, client, mock_db_session):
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
    def test_password_validation(self, client, mock_db_session):
        """Test password validation (if implemented)"""
        weak_passwords = [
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

    @pytest.mark.unit
    def test_register_blank_password_is_rejected_not_500(self, client, mock_db_session):
        """Fixed 2026-07-05: a blank password is a clean 422, not an unhandled 500.

        UserCreate.password now has a validator; previously "" reached
        auth.get_password_hash (raises ValueError) and surfaced as HTTP 500.
        """
        for blank in ("", "   "):
            response = client.post("/api/register", json={
                "name": "Blank Pw",
                "email": "blankpw@example.com",
                "role": "admin",
                "password": blank,
            })
            assert response.status_code == 422, (
                f"blank password {blank!r} should be 422, got {response.status_code}"
            )
            assert response.status_code != 500


class TestIntegration:
    """Integration tests"""

    @pytest.mark.integration
    def test_user_registration_and_login_flow(self, client, mock_db_session):
        """Test complete user registration and login flow"""
        user_data = {
            "name": "Integration Test User",
            "email": "integration@test.com",
            # Approval gate: role is honored and validated (admin|editor|viewer).
            "role": "editor",
            "password": "integration123"
        }

        # Register user
        with patch('controllers.base_controller.create_user') as mock_create:
            mock_create.return_value = make_user_db(user_data)

            register_response = client.post("/api/register", json=user_data)
            assert register_response.status_code == 200

        # Login with registered user
        with patch('controllers.base_controller.authenticate_user') as mock_auth:
            mock_auth.return_value = make_user_db(user_data)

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
        create_response = client.post("/api/projects", json=project_data)
        assert create_response.status_code in [200, 201]

        # Read
        mock_project = make_project_db(project_data)
        mock_db_session.get.return_value = mock_project
        read_response = client.get("/api/projects/1")
        assert read_response.status_code == 200

        # Update
        update_data = {"title": "Updated Integration Project"}
        update_response = client.put("/api/projects/1", json=update_data)
        assert update_response.status_code in [200, 204]

        # Delete
        delete_response = client.delete("/api/projects/1")
        assert delete_response.status_code in [200, 204]

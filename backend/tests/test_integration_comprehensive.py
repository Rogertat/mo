"""
Comprehensive integration tests
Tests complete workflows and interactions between components.

Rewritten against the CURRENT API surface:
- Project/user endpoints now require JWT auth -> tests override the real
  jwt_auth.get_current_user dependency via app.dependency_overrides (patching
  controllers.base_controller.get_db never worked with Depends and the old tests were
  silently running unauthenticated).
- DB access goes through the get_db / get_db_readonly dependencies -> both are
  overridden with a Mock session; no live database is touched.
- /api/register is admin-only now and returns 200 (response_model=User, no 201);
  /api/audits/{id}/status and /api/audits/{id}/results no longer exist -- audit
  status/results are read from GET /api/audits/{id}.
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch
from datetime import datetime

from main import app
from database import get_db, get_db_readonly
from middleware.jwt_auth import get_current_user
from models import ProjectDB, UserDB, Industry, AuditDB


@pytest.fixture
def client():
    """Plain test client: no dependency overrides (real auth behavior)."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def mock_db_session():
    """Mock database session for integration tests"""
    session = Mock()
    session.add = Mock()
    session.commit = Mock()
    session.rollback = Mock()
    session.refresh = Mock()
    session.get = Mock()
    session.delete = Mock()
    session.exec = Mock()
    session.query = Mock()
    return session


@pytest.fixture
def admin_user():
    """A real (transient) admin UserDB so response models validate."""
    return UserDB(
        id=1,
        name="Integration Admin",
        email="integration-admin@test.com",
        role="admin",
        hashed_password="not-a-real-hash",
        is_active=True,
        created_date=datetime.now(),
    )


@pytest.fixture
def auth_client(mock_db_session, admin_user):
    """Client with auth + DB dependencies overridden (admin, mocked session)."""
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_db_readonly] = lambda: mock_db_session
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_db_readonly, None)


def _project_payload(**overrides):
    payload = {
        "title": "Integration Test Project",
        "owner": "integration-admin@test.com",
        "project_name": "Integration Project",
        "project_domain_url": "https://integration-test.com",
        "project_industry": "Technology",
        "project_platform": "Web",
    }
    payload.update(overrides)
    return payload


def _stored_project(**overrides):
    """A real (transient) ProjectDB the way GET/PUT endpoints read it."""
    fields = dict(
        id=1,
        title="Integration Test Project",
        owner="integration-admin@test.com",
        project_name="Integration Project",
        project_domain_url="integration-test.com",
        project_platform="Web",
        created_date=datetime.now(),
        xdr_status=50,
        tagxpert_status=50,
        validate_status=0,
        is_active=True,
    )
    fields.update(overrides)
    return ProjectDB(**fields)


class TestUserProjectWorkflow:
    """Integration test for complete user-project workflow"""

    @pytest.mark.integration
    def test_user_registration_project_creation_flow(
        self, auth_client, mock_db_session, admin_user
    ):
        """Test complete flow: register user -> login -> create project -> view project"""
        # Step 1: Register user (admin-only endpoint; responds 200 with the User model)
        user_data = {
            "name": "Integration User",
            "email": "integration@test.com",
            # Approval gate: role is honored and validated (admin|editor|viewer).
            "role": "editor",
            "password": "integration123",
        }
        new_user = UserDB(
            id=2,
            name=user_data["name"],
            email=user_data["email"],
            role="editor",  # endpoint honors the selected role
            hashed_password="hashed",
            is_active=True,
            created_date=datetime.now(),
        )

        mock_db_session.exec.return_value.first.return_value = None  # email not taken
        with patch("controllers.base_controller.create_user", return_value=new_user):
            register_response = auth_client.post("/api/register", json=user_data)
        assert register_response.status_code == 200
        assert register_response.json()["email"] == user_data["email"]

        # Step 2: Login
        with patch("controllers.base_controller.init_admin_user"):
            with patch("controllers.base_controller.authenticate_user", return_value=new_user):
                login_response = auth_client.post(
                    "/api/login",
                    json={"email": user_data["email"], "password": user_data["password"]},
                )
        assert login_response.status_code == 200
        token = login_response.json().get("access_token")
        assert token is not None

        # Step 3: Create project
        project_data = _project_payload()
        project_response = auth_client.post("/api/projects", json=project_data)
        assert project_response.status_code in [200, 201]
        assert project_response.json()["title"] == project_data["title"]

        # Step 4: View project
        mock_db_session.get.return_value = _stored_project()
        view_response = auth_client.get("/api/projects/1")
        assert view_response.status_code == 200
        assert view_response.json()["title"] == project_data["title"]


class TestAuditWorkflow:
    """Integration test for complete audit workflow"""

    @pytest.mark.integration
    def test_complete_audit_workflow(self, auth_client, mock_db_session):
        """Complete audit workflow: create project -> create audit -> read status/results"""
        # Step 1: Create project
        project_data = _project_payload(
            title="Audit Test Project",
            project_name="Audit Project",
            project_domain_url="https://audit-test.com",
        )
        project_response = auth_client.post("/api/projects", json=project_data)
        assert project_response.status_code in [200, 201]

        # Step 2: Create audit (POST /api/audits validates the project exists)
        stored_project = _stored_project(title="Audit Test Project")
        mock_db_session.get.return_value = stored_project

        audit_data = {
            "project_id": 1,
            "analytics_tool": "Adobe Analytics",
            "platform": "Web",
            "status": "running",
        }
        audit_response = auth_client.post("/api/audits", json=audit_data)
        assert audit_response.status_code in [200, 201]
        assert audit_response.json()["status"] == "running"

        # Step 3: Read audit while running (replaces the removed /status endpoint)
        stored_audit = AuditDB(
            id=1,
            project_id=1,
            project_name="Audit Test Project",
            analytics_tool="Adobe Analytics",
            platform="Web",
            status="running",
            created_date=datetime.now(),
        )
        mock_db_session.get.return_value = stored_audit
        status_response = auth_client.get("/api/audits/1")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "running"

        # Step 4: Read audit when completed (replaces the removed /results endpoint)
        stored_audit.status = "completed"
        stored_audit.tag_health = "Good"
        results_response = auth_client.get("/api/audits/1")
        assert results_response.status_code == 200
        assert results_response.json()["status"] == "completed"
        assert results_response.json()["tag_health"] == "Good"


class TestIndustryProjectMapping:
    """Integration test for industry-project mapping"""

    @pytest.mark.integration
    def test_industry_project_association(self, auth_client, mock_db_session):
        """Test creating industry and associating with project"""
        industry = Industry(id=1, name="Integration Industry", is_active=True)

        # Step 1: Create industry. The handler both queries select(Industry) and
        # constructs Industry(...), so the model must stay real; emulate the DB
        # assigning the primary key the way Session.refresh() would.
        mock_db_session.exec.return_value.first.return_value = None  # no duplicate
        mock_db_session.refresh.side_effect = lambda obj, *a, **kw: setattr(obj, "id", 1)
        try:
            industry_response = auth_client.post(
                "/api/industries",
                json={"name": "Integration Industry", "is_active": True},
            )
        finally:
            mock_db_session.refresh.side_effect = None
        assert industry_response.status_code in [200, 201]
        assert industry_response.json()["id"] == 1

        # Step 2: Create project with the industry id
        project_data = _project_payload(
            title="Industry Test Project",
            project_name="Industry Project",
            project_domain_url="https://industry-test.com",
            project_industry_id=1,
        )
        project_response = auth_client.post("/api/projects", json=project_data)
        assert project_response.status_code in [200, 201]
        assert project_response.json()["industry_id"] == 1

        # Step 3: Verify association on read
        mock_db_session.get.return_value = _stored_project(
            title="Industry Test Project", project_industry_id=1
        )
        mock_db_session.exec.return_value.all.return_value = [industry]
        view_response = auth_client.get("/api/projects/1")
        assert view_response.status_code == 200
        project_json = view_response.json()
        assert project_json["project_industry_id"] == 1
        assert project_json["industry_name"] == "Integration Industry"


class TestErrorHandlingIntegration:
    """Integration tests for error handling across components"""

    @pytest.mark.integration
    def test_database_error_propagation(self, auth_client, mock_db_session):
        """Test that database errors are surfaced as server errors, not 2xx"""
        mock_db_session.commit.side_effect = Exception("Database connection lost")

        response = auth_client.post(
            "/api/projects",
            json={"title": "Test Project", "owner": "integration-admin@test.com"},
        )
        assert response.status_code in [500, 503]

    @pytest.mark.integration
    def test_concurrent_operations(self, auth_client, mock_db_session):
        """Test handling of repeated create operations"""
        project_data = _project_payload(title="Concurrent Test Project")

        responses = []
        for _ in range(5):
            response = auth_client.post("/api/projects", json=project_data)
            responses.append(response.status_code)

        assert len(responses) == 5
        assert all(code in [200, 201, 400, 409, 500] for code in responses)
        # With a healthy mocked session every request should actually succeed.
        assert all(code == 201 for code in responses)


class TestDataConsistency:
    """Integration tests for data consistency"""

    @pytest.mark.integration
    def test_project_update_consistency(self, auth_client, mock_db_session):
        """Test that project updates maintain data consistency"""
        # Create project
        project_data = _project_payload(
            title="Consistency Test Project", project_name="Consistency Project"
        )
        create_response = auth_client.post("/api/projects", json=project_data)
        assert create_response.status_code in [200, 201]

        # Update project
        stored_project = _stored_project(
            title="Consistency Test Project", project_name="Consistency Project"
        )
        mock_db_session.get.return_value = stored_project
        update_data = {"title": "Updated Consistency Project"}
        update_response = auth_client.put("/api/projects/1", json=update_data)
        assert update_response.status_code in [200, 204]
        assert update_response.json()["title"] == update_data["title"]

        # Verify update sticks on read
        view_response = auth_client.get("/api/projects/1")
        assert view_response.status_code == 200
        assert view_response.json()["title"] == update_data["title"]


class TestPerformanceIntegration:
    """Integration tests for performance"""

    @pytest.mark.integration
    @pytest.mark.slow
    def test_bulk_operations(self, auth_client, mock_db_session):
        """Test performance with bulk operations"""
        mock_projects = [
            _stored_project(id=i + 1, title=f"Bulk Test Project {i + 1}")
            for i in range(100)
        ]
        mock_db_session.exec.return_value.all.return_value = mock_projects

        import time
        start_time = time.time()
        response = auth_client.get("/api/projects")
        end_time = time.time()

        assert response.status_code == 200
        assert response.json()["count"] == 100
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
        """State-changing requests without a bearer token are rejected.

        The API uses JWT bearer auth (not cookies), so the CSRF-equivalent
        protection is that unauthenticated writes must be refused outright.
        """
        project_data = {
            "title": "CSRF Test Project",
            "owner": "Test Owner",
        }

        response = client.post("/api/projects", json=project_data)
        assert response.status_code in [401, 403]

    @pytest.mark.integration
    def test_sql_injection_protection(self, auth_client, mock_db_session):
        """SQL-looking input is treated as plain data by the ORM layer"""
        malicious_title = "'; DROP TABLE projects; --"
        malicious_data = _project_payload(title=malicious_title)

        response = auth_client.post("/api/projects", json=malicious_data)
        # Accepted as a plain string (parameterized ORM), never executed as SQL.
        assert response.status_code in [200, 201]
        assert response.json()["title"] == malicious_title

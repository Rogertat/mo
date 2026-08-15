"""
Shared pytest fixtures for all tests
"""
import pytest
from unittest.mock import Mock, MagicMock
from datetime import datetime
from types import SimpleNamespace
import sys
import os

# Isolate CI/local pytest from Jenkins host MySQL/Redis BEFORE any backend import.
# db.engine reads USE_SQLITE at import time; durable page-ledger tests that need
# Redis fail-loud delete AUDIT_DEEP_PAGE_LEDGER_REDIS themselves.
os.environ["USE_SQLITE"] = "true"
os.environ["AUDIT_DEEP_PAGE_LEDGER_REDIS"] = "0"

# crawl4ai mkdir's {CRAWL4_AI_BASE_DIRECTORY or ~}/.crawl4ai at import time.
# Jenkins Backend Test runs as uid 115 with HOME=/, which is not writable
# (build 1510: PermissionError '/.crawl4ai', 30 collection errors).
_home = os.environ.get("HOME") or ""
_crawl_base = os.environ.get("CRAWL4_AI_BASE_DIRECTORY") or ""
if not _crawl_base or _home in ("", "/"):
    _ci_home = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".ci-home")
    try:
        os.makedirs(os.path.join(_ci_home, ".crawl4ai"), exist_ok=True)
        os.environ["CRAWL4_AI_BASE_DIRECTORY"] = _ci_home
        if _home in ("", "/"):
            os.environ["HOME"] = _ci_home
    except OSError:
        import tempfile as _tempfile
        _tmp_home = _tempfile.mkdtemp(prefix="pytest-home-")
        os.environ["CRAWL4_AI_BASE_DIRECTORY"] = _tmp_home
        if _home in ("", "/"):
            os.environ["HOME"] = _tmp_home

# Add parent directory to path to allow imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# jwt_auth.py (from the develop merge) now REQUIRES a JWT signing secret at import time. Provide a
# test-only default so the suite is self-contained, but ONLY if no real secret is configured — a
# real JWT_SECRET / SECRET_KEY from the environment or .env always wins. Production is untouched
# (this runs only under pytest).
if not (os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY")):
    os.environ["JWT_SECRET"] = "test-only-jwt-secret-not-for-production"


class _HealMappingRow:
    def __init__(self, data: dict):
        self.mapping_kind = data["mapping_kind"]
        self.source_key = data["source_key"]
        self.target_key = data.get("target_key")
        self.canonical_trigger = data.get("canonical_trigger")
        self.is_active = data.get("is_active", True)


def _warm_tracking_blueprint_cache() -> None:
    """Seed the blueprint registry from defaults so tests never open MySQL."""
    from core.contract.blueprint.defaults import default_tracking_blueprint_rows
    from core.contract.blueprint.models import TrackingBlueprintRegistry
    import core.contract.blueprint.registry as blueprint_registry

    rows = [SimpleNamespace(**row) for row in default_tracking_blueprint_rows()]
    blueprint_registry._cached_registry = TrackingBlueprintRegistry.from_rows(rows)


def _warm_audit_interaction_filter_cache() -> None:
    """Seed interaction-filter cache from registry JSON so tests never open MySQL."""
    from core.audit.interaction_filter_defaults import (
        default_audit_interaction_filter_mapping_rows,
        default_filter_keys,
    )
    from core.audit.interaction_filter_mappings import AuditInteractionFilters
    import core.audit.interaction_filter_service as filter_service

    key_rows = [SimpleNamespace(**row) for row in default_filter_keys()]
    mapping_rows = [
        SimpleNamespace(**row) for row in default_audit_interaction_filter_mapping_rows()
    ]
    filter_service._cached_filters = AuditInteractionFilters.from_rows(
        key_rows, mapping_rows
    )


@pytest.fixture(scope="session", autouse=True)
def isolate_test_datastore():
    """Use SQLite and warm registries so CI does not need localhost MySQL."""
    from sqlmodel import SQLModel

    import models  # noqa: F401 — register metadata
    from database import DatabaseSessionManager, engine

    SQLModel.metadata.create_all(engine)
    _warm_tracking_blueprint_cache()
    _warm_audit_interaction_filter_cache()
    try:
        from core.contract.blueprint.registry import refresh_tracking_blueprint_registry
        from core.audit.interaction_filter_service import refresh_audit_interaction_filters
        from db.query.audit_interaction_filter_queries import (
            seed_default_audit_interaction_filters,
        )
        from db.query.tracking_blueprint_queries import seed_default_tracking_blueprints

        with DatabaseSessionManager() as session:
            seed_default_audit_interaction_filters(session)
            seed_default_tracking_blueprints(session)
            refresh_audit_interaction_filters(session, seed=False)
            refresh_tracking_blueprint_registry(session)
    except Exception:
        # Cache warming above is enough for unit tests that never write.
        _warm_tracking_blueprint_cache()
        _warm_audit_interaction_filter_cache()
    yield


@pytest.fixture(scope="session", autouse=True)
def heal_interaction_mappings_cache():
    """Warm in-memory heal interaction mappings for unit tests without MySQL."""
    from core.heal.interaction_defaults import default_heal_interaction_mapping_rows
    from core.heal.mappings import HealInteractionMappings
    import core.heal.interaction_config as heal_config_service
    rows = [
        _HealMappingRow(row) for row in default_heal_interaction_mapping_rows()
    ]
    heal_config_service._cached_mappings = HealInteractionMappings.from_rows(rows)
    yield
    heal_config_service.invalidate_heal_interaction_mappings_cache()


@pytest.fixture
def mock_db_session():
    """Create a mock database session"""
    session = Mock()
    session.commit = Mock()
    session.rollback = Mock()
    session.close = Mock()
    session.add = Mock()
    session.delete = Mock()
    session.refresh = Mock()
    session.execute = Mock()
    return session


@pytest.fixture
def sample_user_data():
    """Sample user data for testing"""
    return {
        "name": "Test User",
        "email": "test@example.com",
        "role": "admin",
        "password": "password123"
    }


@pytest.fixture
def sample_project_data():
    """Sample project data for testing"""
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
def sample_industry_data():
    """Sample industry data for testing"""
    return {
        "name": "Technology",
        "is_active": True
    }


@pytest.fixture
def sample_autotag_data():
    """Sample autotag configuration data"""
    return {
        "project_id": 1,
        "property_id": "PR123",
        "company_id": "CO123",
        "name": "Auto-Tag Configuration",
        "ims": "IMS123",
        "client_id": "client123",
        "client_secret": "secret123",
        "scopes": "read write",
        "report_suite_dev": "dev123",
        "report_suite_staging": "staging123",
        "report_suite_prod": "prod123"
    }


@pytest.fixture
def mock_token_storage():
    """Mock token storage for testing"""
    from datetime import datetime, timedelta, timezone
    
    return {
        "access_token": "test_token_123",
        "token_type": "Bearer",
        "expires_in": 3600,
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)
    }


@pytest.fixture
def mock_expired_token_storage():
    """Mock expired token storage for testing"""
    from datetime import datetime, timedelta, timezone
    
    return {
        "access_token": "expired_token_123",
        "token_type": "Bearer",
        "expires_in": 3600,
        "expires_at": datetime.now(timezone.utc) - timedelta(hours=1)
    }


@pytest.fixture
def sample_event_data():
    """Sample event data for testing"""
    return {
        "name": "event1",
        "is_active": True,
        "Context": "Global",
        "Adobe_Analytics_Name": "event1",
        "Type": "Custom",
        "visibility": "Global",
        "description": "Test event"
    }


@pytest.fixture
def sample_property_data():
    """Sample property data for testing"""
    return {
        "name": "Page Name",
        "is_active": True,
        "Context": "Page",
        "Adobe_Analytics_Name": "pagename",
        "Status": "Enabled",
        "Platforms": "Web"
    }


@pytest.fixture
def sample_evar_data():
    """Sample eVar data for testing"""
    return {
        "name": "eVar1",
        "is_active": True,
        "Context": "Page",
        "Adobe_Analytics_Name": "evar1",
        "Status": "Enabled",
        "Platforms": "Web"
    }


@pytest.fixture
def sample_dimension_data():
    """Sample dimension data for testing"""
    return {
        "name": "Country",
        "is_active": True
    }


@pytest.fixture
def sample_metric_data():
    """Sample metric data for testing"""
    return {
        "name": "Page Views",
        "is_active": True
    }


@pytest.fixture
def sample_goal_data():
    """Sample goal data for testing"""
    return {
        "name": "Increase Sales",
        "is_active": True
    }


@pytest.fixture
def sample_kpi_data():
    """Sample KPI data for testing"""
    return {
        "name": "Conversion Rate",
        "is_active": True
    }


@pytest.fixture
def sample_kpi_category_data():
    """Sample KPI category data for testing"""
    return {
        "name": "Conversion",
        "is_active": True
    }


@pytest.fixture
def mock_httpx_client():
    """Mock httpx client for testing HTTP requests"""
    return Mock()


@pytest.fixture
def mock_logger():
    """Mock logger for testing"""
    return Mock()


@pytest.fixture
def sample_file_data():
    """Sample file data for testing"""
    return b"Sample file content for testing"


@pytest.fixture(scope="session")
def test_database_url():
    """Get test database URL"""
    return "sqlite:///./test_projects.db"


@pytest.fixture
def mock_app():
    """Mock FastAPI app"""
    from fastapi import FastAPI
    
    return Mock(spec=FastAPI)


@pytest.fixture
def mock_request():
    """Mock HTTP request"""
    request = Mock()
    request.method = "GET"
    request.url.path = "/api/test"
    return request


@pytest.fixture
def mock_response():
    """Mock HTTP response"""
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"message": "success"}
    return response


# --------------------------------------------------------------------------- #
# AEP test harness fixtures (WBS 0.5) — mocked Reactor/Platform + mock client
# --------------------------------------------------------------------------- #
@pytest.fixture
def aep_credentials():
    """A valid-looking AdobeCredentials for AEP/Reactor tests."""
    from core.deploy.orchestrator import AdobeCredentials

    return AdobeCredentials(
        client_secret="secret",
        api_key="client-id",
        ims_org="ORG@AdobeOrg",
        technical_account_id="account@techacct.adobe.com",
        company_id="CO123",
    )


@pytest.fixture
def mock_aep_client():
    """A ready-to-use MockAEPClient (canned IDs, no network)."""
    from core.platform.aep_websdk.aep_client import MockAEPClient

    return MockAEPClient(tenant_id="_acme")


@pytest.fixture
def adobe_http_mock(monkeypatch):
    """Install an httpx.MockTransport routing Adobe IMS/Reactor/Platform calls.

    Patches ``core.deploy.orchestrator.httpx.AsyncClient`` for the duration of the test so the
    real ``AutotagService`` methods run against canned responses (no network).

    Usage::

        adobe_http_mock(routes={
            "ims/token/v3": (200, {"access_token": "tok"}),
            "/companies": (200, {"data": [{"id": "CO123"}]}),
            "schemaregistry/stats": (403, {"message": "Api Key is invalid"}),
            "*": (404, {"error": "unmatched"}),   # optional default
        })

    or pass a custom ``handler(request) -> httpx.Response``.
    """
    import httpx
    import core.deploy.orchestrator

    real_async_client = httpx.AsyncClient  # capture before patching (avoid recursion)

    def _install(handler=None, *, routes=None):
        if handler is None:
            route_map = dict(routes or {})

            def handler(request: "httpx.Request") -> "httpx.Response":  # type: ignore
                url = str(request.url)
                for needle, resp in route_map.items():
                    if needle != "*" and needle in url:
                        status, payload = resp
                        return httpx.Response(status, json=payload)
                if "*" in route_map:
                    status, payload = route_map["*"]
                    return httpx.Response(status, json=payload)
                return httpx.Response(404, json={"unmatched": url})

        def make_client(*args, **kwargs):
            kwargs.pop("transport", None)
            return real_async_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(core.deploy.orchestrator.httpx, "AsyncClient", make_client)
        return handler

    return _install


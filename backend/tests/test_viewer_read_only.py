"""Viewer audit operators vs remaining read-only writes.

Viewers may Diagnose, run/re-audit, and schedule. Heal, rollback, configuration,
project rename/delete, and validation stay 403. Editors keep owner-scoped reads.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from database import get_db
from db.engine import get_db_readonly
from main import app
from middleware.jwt_auth import get_current_user
from models import ActivityLogDB, AuditDB, ProjectDB, UserDB

ADMIN = UserDB(id=1, name="admin", email="admin@example.com", role="admin", hashed_password="x")
EDITOR = UserDB(id=2, name="editor", email="editor@example.com", role="editor", hashed_password="x")
VIEWER = UserDB(
    id=3,
    name="viewer",
    email="viewer@example.com",
    role="viewer",
    hashed_password="x",
    allowed_domain="example.com",
)


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (ProjectDB, AuditDB, ActivityLogDB, UserDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="Editor Site", owner="editor@example.com"))
        s.add(ProjectDB(id=2, title="Admin Site", owner="admin@example.com"))
        s.commit()
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _client(engine, user, *, raise_server_exceptions=True):
    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_db_readonly] = _get_db_override
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, base_url="http://testserver", raise_server_exceptions=raise_server_exceptions)


# --------------------------------------------------------------------------- #
# Read scope
# --------------------------------------------------------------------------- #
def test_viewer_sees_all_projects(engine):
    resp = _client(engine, VIEWER).get("/api/projects")
    assert resp.status_code == 200, resp.text
    titles = {p["title"] for p in resp.json()["projects"]}
    assert titles == {"Editor Site", "Admin Site"}


def test_editor_still_sees_only_own_projects(engine):
    resp = _client(engine, EDITOR).get("/api/projects")
    assert resp.status_code == 200, resp.text
    titles = {p["title"] for p in resp.json()["projects"]}
    assert titles == {"Editor Site"}


def test_viewer_reads_any_project_detail_and_audits(engine):
    client = _client(engine, VIEWER)
    assert client.get("/api/projects/1").status_code == 200
    assert client.get("/api/projects/2").status_code == 200
    assert client.get("/api/projects/2/audits").status_code == 200


def test_editor_cannot_read_someone_elses_project(engine):
    client = _client(engine, EDITOR)
    assert client.get("/api/projects/1").status_code == 200
    assert client.get("/api/projects/2").status_code == 403


# --------------------------------------------------------------------------- #
# Write denial matrix (403 BEFORE ownership/side effects)
# --------------------------------------------------------------------------- #
VIEWER_FORBIDDEN_WRITES = [
    ("put", "/api/projects/1", {"title": "Renamed"}),
    ("delete", "/api/projects/1", None),
    ("put", "/api/projects/1/status", {"xdr_status": 100}),
    ("post", "/api/audit-logs", {"project_id": 1, "log_type": "audit"}),
    ("delete", "/api/analytics-presence-audit/1", None),
    ("put", "/api/settings/integrations/web-proxy", {"enabled": True}),
    ("put", "/api/settings/integrations/inactive-pixel-archive", {"enabled": True}),
    ("put", "/api/xrapper", {"project_id": 1}),
    ("post", "/api/validation/validate-sync", {"project_id": 1}),
    ("post", "/api/validation/abort", None),
]

VIEWER_AUDIT_WRITES = [
    (
        "post",
        "/api/projects",
        {"title": "New", "owner": "viewer@example.com", "project_domain_url": "https://example.com"},
    ),
    ("post", "/api/audits", {"project_id": 1, "audit_type": "quick"}),
    (
        "post",
        "/api/audit-schedules",
        {
            "project_id": 1,
            "target_url": "https://example.com",
            "schedule_type": "daily",
            "frequency": "daily",
            "scan_type": "deep_scan",
        },
    ),
    ("post", "/api/audit-schedules/1/run-now", None),
    ("post", "/api/analytics-presence-audit/some-session/cancel", None),
]


@pytest.mark.parametrize("method,path,body", VIEWER_FORBIDDEN_WRITES)
def test_viewer_gets_403_on_non_audit_mutations(engine, method, path, body):
    client = _client(engine, VIEWER)
    resp = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert resp.status_code == 403, f"{method.upper()} {path} -> {resp.status_code}: {resp.text[:200]}"
    assert "read-only" in resp.json()["detail"].lower()


@pytest.mark.parametrize("method,path,body", VIEWER_AUDIT_WRITES)
def test_viewer_is_not_forbidden_on_audit_lifecycle_writes(engine, method, path, body):
    client = _client(engine, VIEWER, raise_server_exceptions=False)
    resp = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert resp.status_code != 403, f"{method.upper()} {path} -> {resp.status_code}: {resp.text[:200]}"


ADMIN_ONLY_CONFIG_CALLS = [
    ("put", "/api/heal/interaction-mappings", {"mappings": {}}),
    ("put", "/api/audit/interaction-filters", {"filter_keys": [], "mappings": []}),
    ("post", "/api/audit/interaction-filters/bootstrap", None),
    ("delete", "/api/audit/interaction-filters/keys/somekey", None),
]


@pytest.mark.parametrize("user", [VIEWER, EDITOR])
@pytest.mark.parametrize("method,path,body", ADMIN_ONLY_CONFIG_CALLS)
def test_global_heal_and_filter_config_is_admin_only(engine, user, method, path, body):
    client = _client(engine, user)
    resp = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert resp.status_code == 403, f"{method.upper()} {path} -> {resp.status_code}: {resp.text[:200]}"


def test_viewer_denial_happens_before_ownership(engine):
    """Even a project the viewer 'owns' is immutable — deny beats ownership."""
    with Session(engine) as s:
        s.add(ProjectDB(id=3, title="Viewer Site", owner="viewer@example.com"))
        s.commit()
    resp = _client(engine, VIEWER).put("/api/projects/3", json={"title": "Nope"})
    assert resp.status_code == 403
    with Session(engine) as s:
        assert s.get(ProjectDB, 3).title == "Viewer Site"

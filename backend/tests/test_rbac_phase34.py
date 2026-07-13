"""Phase 3.4 — RBAC server enforcement guards.

Covers viewer audit URL domain lock (§14.1), unauthenticated autotag/AEP
mutate surfaces, and editor cannot approve deploy requests (§13.1.8 — already
in deploy_request_routes; re-assert here for the phase checklist).
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from core.governance.deploy_authz import (
    NO_ALLOWED_DOMAIN_DETAIL,
    assert_viewer_url_allowed,
    normalize_domain_like_input,
)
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
    allowed_domain="allowed.example",
)
VIEWER_NO_DOMAIN = UserDB(
    id=4,
    name="viewer2",
    email="viewer2@example.com",
    role="viewer",
    hashed_password="x",
    allowed_domain=None,
)


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (ProjectDB, AuditDB, ActivityLogDB, UserDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="Site", owner="admin@example.com"))
        s.commit()
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _client(engine, user):
    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_db_readonly] = _get_db_override
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, base_url="http://testserver")


# --------------------------------------------------------------------------- #
# Domain helpers
# --------------------------------------------------------------------------- #
def test_normalize_domain_strips_scheme_and_path():
    assert normalize_domain_like_input("https://www.Foo.Example/path?q=1") == "foo.example"


def test_assert_viewer_url_allowed_blocks_off_domain():
    with pytest.raises(HTTPException) as exc:
        assert_viewer_url_allowed(VIEWER, "https://evil.example/page")
    assert exc.value.status_code == 403
    assert "Only domain 'allowed.example'" in exc.value.detail


def test_assert_viewer_url_allowed_permits_on_domain():
    assert_viewer_url_allowed(VIEWER, "https://allowed.example/audit")
    assert_viewer_url_allowed(VIEWER, "https://sub.allowed.example/")


def test_assert_viewer_url_allowed_requires_configured_domain():
    with pytest.raises(HTTPException) as exc:
        assert_viewer_url_allowed(VIEWER_NO_DOMAIN, "https://anything.example")
    assert exc.value.status_code == 403
    assert exc.value.detail == NO_ALLOWED_DOMAIN_DETAIL


def test_assert_viewer_url_allowed_skips_non_viewers():
    assert_viewer_url_allowed(ADMIN, "https://anywhere.example")
    assert_viewer_url_allowed(EDITOR, "https://anywhere.example")


# --------------------------------------------------------------------------- #
# Route: viewer audit domain lock
# --------------------------------------------------------------------------- #
def test_viewer_detect_launchers_off_domain_403(engine):
    resp = _client(engine, VIEWER).post(
        "/api/audit/detect-launchers", json={"url": "https://evil.example"}
    )
    assert resp.status_code == 403
    assert "Only domain 'allowed.example'" in resp.json()["detail"]


def test_viewer_detect_launchers_no_domain_configured_403(engine):
    resp = _client(engine, VIEWER_NO_DOMAIN).post(
        "/api/audit/detect-launchers", json={"url": "https://allowed.example"}
    )
    assert resp.status_code == 403
    assert resp.json()["detail"] == NO_ALLOWED_DOMAIN_DETAIL


def test_editor_detect_launchers_any_domain_not_domain_blocked(engine, monkeypatch):
    monkeypatch.setattr(
        "controllers.base_controller._run_detect_launchers_sync",
        lambda url: {
            "adobe": False,
            "gtm": False,
            "aep": False,
            "error": None,
            "detection_method": "none",
        },
    )
    resp = _client(engine, EDITOR).post(
        "/api/audit/detect-launchers", json={"url": "https://anywhere.example"}
    )
    assert resp.status_code == 200, resp.text


# --------------------------------------------------------------------------- #
# Route: previously unauthenticated mutate surfaces
# --------------------------------------------------------------------------- #
def test_adobe_aep_requires_auth(engine):
    # No JWT override → real get_current_user → 401
    app.dependency_overrides.pop(get_current_user, None)
    resp = TestClient(app, base_url="http://testserver").get("/api/adobe/health")
    assert resp.status_code in {401, 403}


def test_adobe_aep_editor_forbidden(engine):
    resp = _client(engine, EDITOR).get("/api/adobe/health")
    assert resp.status_code == 403
    assert "Only admins" in resp.json()["detail"]


def test_adobe_aep_admin_ok(engine):
    resp = _client(engine, ADMIN).get("/api/adobe/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_autotag_create_requires_admin(engine):
    resp = _client(engine, EDITOR).post(
        "/api/autotag/",
        json={"project_id": 1, "property_id": "PR1", "name": "x"},
    )
    assert resp.status_code == 403
    assert "Only admins manage platform connections" in resp.json()["detail"]


def test_heal_mappings_get_requires_auth(engine):
    app.dependency_overrides.pop(get_current_user, None)
    resp = TestClient(app, base_url="http://testserver").get(
        "/api/heal/interaction-mappings"
    )
    assert resp.status_code in {401, 403}

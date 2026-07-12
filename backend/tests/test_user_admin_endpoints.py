"""User-management endpoints under the approval gate.

All seven endpoints (register, list, create, update, status, delete,
bulk-delete) are admin-only, and the create paths HONOR the selected role
(admin | editor | viewer) instead of minting admins regardless of the dialog.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from database import get_db
from main import app
from middleware.jwt_auth import get_current_user
from models import ActivityLogDB, UserDB

ADMIN = UserDB(id=1, name="admin", email="admin@example.com", role="admin", hashed_password="x")
EDITOR = UserDB(id=2, name="editor", email="editor@example.com", role="editor", hashed_password="x")
VIEWER = UserDB(id=3, name="viewer", email="viewer@example.com", role="viewer", hashed_password="x")


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (UserDB, ActivityLogDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        for user in (ADMIN, EDITOR, VIEWER):
            s.add(
                UserDB(
                    id=user.id, name=user.name, email=user.email,
                    role=user.role, hashed_password="x",
                )
            )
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
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app, base_url="http://testserver")


def _new_user_body(email, role=None):
    body = {"name": "New User", "email": email, "password": "Str0ngPass!"}
    if role is not None:
        body["role"] = role
    return body


# --------------------------------------------------------------------------- #
# Admin-only gating
# --------------------------------------------------------------------------- #
GATED_CALLS = [
    ("post", "/api/register", _new_user_body("x@example.com")),
    ("get", "/api/users", None),
    ("post", "/api/users", _new_user_body("x@example.com")),
    ("put", "/api/users/2", {"name": "Renamed"}),
    ("patch", "/api/users/2/status", {"is_active": False}),
    ("delete", "/api/users/2", None),
    ("post", "/api/users/bulk-delete", {"user_ids": [2]}),
]


@pytest.mark.parametrize("user", [EDITOR, VIEWER])
@pytest.mark.parametrize("method,path,body", GATED_CALLS)
def test_non_admin_cannot_touch_user_management(engine, user, method, path, body):
    client = _client(engine, user)
    resp = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert resp.status_code == 403, f"{method.upper()} {path} -> {resp.status_code}: {resp.text[:200]}"


def test_editor_cannot_self_promote(engine):
    resp = _client(engine, EDITOR).put("/api/users/2", json={"role": "admin"})
    assert resp.status_code == 403
    with Session(engine) as s:
        assert s.get(UserDB, 2).role == "editor"


# --------------------------------------------------------------------------- #
# Role honored on both create paths
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", ["/api/users", "/api/register"])
@pytest.mark.parametrize("role", ["editor", "viewer", "admin"])
def test_create_paths_honor_selected_role(engine, path, role):
    email = f"new-{role}@example.com"
    resp = _client(engine, ADMIN).post(path, json=_new_user_body(email, role))
    assert resp.status_code == 200, resp.text
    with Session(engine) as s:
        created = s.exec(select(UserDB).where(UserDB.email == email)).one()
        assert created.role == role
        assert created.is_active is True


@pytest.mark.parametrize("path", ["/api/users", "/api/register"])
def test_create_rejects_unknown_role(engine, path):
    resp = _client(engine, ADMIN).post(
        path, json=_new_user_body("bad@example.com", "superuser")
    )
    assert resp.status_code == 400
    assert "role must be one of" in resp.json()["detail"]
    with Session(engine) as s:
        assert s.exec(select(UserDB).where(UserDB.email == "bad@example.com")).first() is None


def test_create_without_role_defaults_to_admin_for_back_compat(engine):
    resp = _client(engine, ADMIN).post("/api/users", json=_new_user_body("legacy@example.com"))
    assert resp.status_code == 200, resp.text
    with Session(engine) as s:
        assert s.exec(select(UserDB).where(UserDB.email == "legacy@example.com")).one().role == "admin"


def test_reactivation_honors_the_newly_selected_role(engine):
    with Session(engine) as s:
        s.add(
            UserDB(
                id=9, name="Old", email="revive@example.com", role="admin",
                hashed_password="x", is_active=False,
            )
        )
        s.commit()
    resp = _client(engine, ADMIN).post(
        "/api/users", json=_new_user_body("revive@example.com", "viewer")
    )
    assert resp.status_code == 200, resp.text
    with Session(engine) as s:
        revived = s.get(UserDB, 9)
        assert revived.is_active is True
        assert revived.role == "viewer"


def test_admin_update_still_validates_role(engine):
    client = _client(engine, ADMIN)
    assert client.put("/api/users/2", json={"role": "superuser"}).status_code == 400
    resp = client.put("/api/users/2", json={"role": "viewer"})
    assert resp.status_code == 200, resp.text
    with Session(engine) as s:
        assert s.get(UserDB, 2).role == "viewer"

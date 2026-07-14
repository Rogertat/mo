"""Tests for the per-login deploy-credentials session store + its routes.

Store: lifecycle, validation, TTL expiry, 428 resolution, company_id backfill.
Routes: admin-only POST/GET, any-authed DELETE, secrets never echoed.
POST verifies credentials against Adobe IMS before storing.
"""

from datetime import timedelta

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from middleware.jwt_auth import get_current_user
from models import UserDB
from controllers import deploy_credentials_controller
from core.governance import deploy_credentials_session as session_store
from core.governance.deploy_credentials_session import (
    CREDENTIALS_INVALID_DETAIL,
    CREDENTIALS_REQUIRED_DETAIL,
    clear_deploy_credentials,
    deploy_credentials_status,
    is_ims_client_auth_failure,
    reject_invalid_session_credentials,
    reset_deploy_credentials_store_for_tests,
    resolve_deploy_credentials,
    store_deploy_credentials,
)

BASE = "/api/autotag/deploy-credentials/session"

VALID_CREDS = {
    "client_id": "cid",
    "client_secret": "shh",
    "ims_org": "ORG@AdobeOrg",
    "technical_account_id": "ta@techacct.adobe.com",
}


def _user(uid, role, email=None):
    return UserDB(
        id=uid,
        name=role,
        email=email or f"{role}{uid}@example.com",
        role=role,
        hashed_password="x",
    )


ADMIN = _user(1, "admin")
EDITOR = _user(2, "editor")
VIEWER = _user(3, "viewer")


@pytest.fixture(autouse=True)
def _clean_store():
    reset_deploy_credentials_store_for_tests()
    yield
    reset_deploy_credentials_store_for_tests()


@pytest.fixture(autouse=True)
def _mock_ims_authenticate(monkeypatch):
    """POST /session calls Adobe IMS; unit tests stub a successful token."""

    async def _ok(self, credentials):
        return "test-access-token"

    monkeypatch.setattr(
        "controllers.deploy_credentials_controller.AutotagService.authenticate",
        _ok,
    )


def _client(user):
    app = FastAPI()
    app.include_router(deploy_credentials_controller.router)
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


# --------------------------------------------------------------------------- #
# Store unit behavior
# --------------------------------------------------------------------------- #
def test_store_and_resolve_roundtrip():
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    creds = resolve_deploy_credentials(ADMIN)
    assert creds.client_secret == "shh"
    assert creds.api_key == "cid"
    assert creds.ims_org == "ORG@AdobeOrg"


def test_store_rejects_incomplete_secrets():
    with pytest.raises(HTTPException) as exc:
        store_deploy_credentials(ADMIN.id, {"client_id": "cid"})
    assert exc.value.status_code == 422
    assert "Client secret" in exc.value.detail
    assert deploy_credentials_status(ADMIN.id) == {"present": False, "saved_at": None}


def test_resolve_without_entry_is_428():
    with pytest.raises(HTTPException) as exc:
        resolve_deploy_credentials(ADMIN)
    assert exc.value.status_code == 428
    assert exc.value.detail == CREDENTIALS_REQUIRED_DETAIL


def test_resolve_is_per_user():
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    other_admin = _user(99, "admin")
    with pytest.raises(HTTPException) as exc:
        resolve_deploy_credentials(other_admin)
    assert exc.value.status_code == 428


def test_resolve_backfills_company_id_from_schema_only_when_missing():
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    creds = resolve_deploy_credentials(ADMIN, {"company_id": "CO123"})
    assert creds.company_id == "CO123"

    store_deploy_credentials(ADMIN.id, {**VALID_CREDS, "company_id": "COsession"})
    creds = resolve_deploy_credentials(ADMIN, {"company_id": "COschema"})
    assert creds.company_id == "COsession"  # session wins when it has one


def test_entry_expires_after_ttl(monkeypatch):
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    entry = session_store._store[ADMIN.id]
    entry["saved_at"] = entry["saved_at"] - session_store.SESSION_CREDENTIALS_TTL - timedelta(minutes=1)
    assert deploy_credentials_status(ADMIN.id)["present"] is False
    with pytest.raises(HTTPException) as exc:
        resolve_deploy_credentials(ADMIN)
    assert exc.value.status_code == 428


def test_clear_removes_entry():
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    assert clear_deploy_credentials(ADMIN.id) is True
    assert clear_deploy_credentials(ADMIN.id) is False
    with pytest.raises(HTTPException):
        resolve_deploy_credentials(ADMIN)


def test_reject_invalid_session_clears_and_raises_428():
    store_deploy_credentials(ADMIN.id, VALID_CREDS)
    with pytest.raises(HTTPException) as exc:
        reject_invalid_session_credentials(ADMIN.id)
    assert exc.value.status_code == 428
    assert exc.value.detail == CREDENTIALS_INVALID_DETAIL
    assert deploy_credentials_status(ADMIN.id)["present"] is False


def test_is_ims_client_auth_failure_detects_invalid_client():
    assert is_ims_client_auth_failure(
        HTTPException(
            status_code=400,
            detail='Authentication failed: {"error":"invalid_client","error_description":"invalid client_id parameter"}',
        )
    )
    assert not is_ims_client_auth_failure(HTTPException(status_code=400, detail="property missing"))


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
def test_admin_session_lifecycle_over_http():
    client = _client(ADMIN)
    resp = client.get(BASE)
    assert resp.status_code == 200
    assert resp.json() == {"present": False, "saved_at": None}

    resp = client.post(BASE, json=VALID_CREDS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["present"] is True
    assert body["saved_at"]
    # Secrets never echo back from any session route.
    assert "shh" not in resp.text

    resp = client.get(BASE)
    assert resp.json()["present"] is True
    assert "shh" not in resp.text

    resp = client.delete(BASE)
    assert resp.status_code == 200
    assert resp.json() == {"cleared": True}
    assert client.get(BASE).json()["present"] is False


def test_post_rejects_ims_invalid_client(monkeypatch):
    async def _fail(self, credentials):
        raise HTTPException(
            status_code=400,
            detail='Authentication failed: {"error":"invalid_client","error_description":"invalid client_id parameter"}',
        )

    monkeypatch.setattr(
        "controllers.deploy_credentials_controller.AutotagService.authenticate",
        _fail,
    )
    resp = _client(ADMIN).post(BASE, json=VALID_CREDS)
    assert resp.status_code == 422
    assert "Adobe rejected these credentials" in resp.json()["detail"]
    assert deploy_credentials_status(ADMIN.id)["present"] is False


@pytest.mark.parametrize("user", [EDITOR, VIEWER])
def test_non_admin_cannot_store_or_probe(user):
    client = _client(user)
    assert client.post(BASE, json=VALID_CREDS).status_code == 403
    assert client.get(BASE).status_code == 403


def test_any_authed_user_can_fire_logout_delete():
    store_deploy_credentials(EDITOR.id, VALID_CREDS)  # hypothetical stale entry
    resp = _client(EDITOR).delete(BASE)
    assert resp.status_code == 200
    assert resp.json() == {"cleared": True}


def test_post_with_incomplete_body_is_422_over_http():
    resp = _client(ADMIN).post(BASE, json={"client_id": "cid"})
    assert resp.status_code == 422
    assert "Missing credential fields" in resp.json()["detail"]

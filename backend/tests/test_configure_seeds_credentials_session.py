"""Saving the connect/configure form seeds the deploy-credentials session (D4 ergonomics).

The bug: heal/rollback resolve Adobe secrets EXCLUSIVELY from the per-login
session store, so an admin who had just typed full credentials into
"Reconfigure AEP Web SDK" was immediately re-asked for the same credentials by
the first Auto Heal's 428 dialog. POST /api/autotag/configure now seeds the
session store from the saved schema (best-effort — an incomplete schema leaves
the 428 flow in place and never breaks the save).
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from controllers import autotag_controller
from core.governance.deploy_credentials_session import (
    deploy_credentials_status,
    reset_deploy_credentials_store_for_tests,
)
from database import get_db
from middleware.jwt_auth import get_current_user
from models import ProjectDB, UserDB

ADMIN = UserDB(id=91, name="admin", email="admin-seed@example.com", role="admin", hashed_password="x")

FULL_SCHEMA = {
    "client_id": "cid-123",
    "client_secret": "shh-456",
    "organization_id": "ORG@AdobeOrg",
    "technical_account_id": "ta@techacct.adobe.com",
    "company_id": "COMP@AdobeOrg",
}


class _FirstNone:
    def first(self):
        return None

    def all(self):
        return []


class _FakeSession:
    """Minimal Session stand-in for the no-existing-config configure path."""

    def get(self, model, pk):
        if model is ProjectDB:
            return ProjectDB(id=pk, name="Seed Test Project", user="admin-seed@example.com")
        return None

    def exec(self, *_args, **_kwargs):
        return _FirstNone()

    def add(self, _obj):
        pass

    def commit(self):
        pass

    def refresh(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = 777

    def rollback(self):
        pass


@pytest.fixture(autouse=True)
def _clean_store():
    reset_deploy_credentials_store_for_tests()
    yield
    reset_deploy_credentials_store_for_tests()


def _client():
    app = FastAPI()
    app.include_router(autotag_controller.router)
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    app.dependency_overrides[get_db] = lambda: _FakeSession()
    return TestClient(app)


def _post_configure(client, schema):
    return client.post(
        "/api/autotag/configure",
        json={
            "project_id": 396,
            "auto_tag_schema_details": schema,
            "auto_tag_project_details": {"project_title": "Seed Test Project"},
        },
    )


def test_configure_save_seeds_session_store():
    assert deploy_credentials_status(ADMIN.id)["present"] is False

    resp = _post_configure(_client(), dict(FULL_SCHEMA))

    assert resp.status_code == 200, resp.text
    assert deploy_credentials_status(ADMIN.id)["present"] is True


def test_configure_save_with_incomplete_schema_still_succeeds_without_seeding():
    resp = _post_configure(_client(), {"client_id": "cid-only", "property_name": "P"})

    assert resp.status_code == 200, resp.text
    assert deploy_credentials_status(ADMIN.id)["present"] is False


def test_configure_save_does_not_seed_masked_secret():
    """A remaining \"***\" mask must not overwrite an authenticated session."""
    from core.governance.deploy_credentials_session import store_deploy_credentials

    store_deploy_credentials(
        ADMIN.id,
        {
            "client_id": "cid-existing",
            "client_secret": "real-secret",
            "organization_id": "ORG@AdobeOrg",
        },
    )
    assert deploy_credentials_status(ADMIN.id)["present"] is True

    resp = _post_configure(
        _client(),
        {
            "client_id": "cid-existing",
            "client_secret": "***",
            "organization_id": "ORG@AdobeOrg",
            "company_id": "COMP@AdobeOrg",
            "property_name": "P",
        },
    )

    assert resp.status_code == 200, resp.text
    # Session remains present from the prior authenticated seed; masked configure
    # must not clear or replace it with "***".
    assert deploy_credentials_status(ADMIN.id)["present"] is True

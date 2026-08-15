"""Fix 4 (2026-07-05): the /aep/rollback endpoint behind the Roll Back button.

Covers the two bugs that made the button dead end-to-end:
- live mode must build an AUTHENTICATED TagsClient from the admin's per-login
  SESSION credentials (approval gate, D4 — stored-schema secrets are no longer
  consulted; a bare RealTagsClient(None) crashed on the first Reactor call);
- an already-rolled-back heal must 400 with the exact "already rolled back"
  phrase the frontend treats as success;
- without a session entry the endpoint answers 428 so the UI reopens the
  credentials dialog.

Uses app.dependency_overrides (never patch() a Depends — see CLAUDE.md).
"""
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from middleware.jwt_auth import create_access_token
from main import app
from models import UserDB
from core.governance.deploy_credentials_session import (
    CREDENTIALS_REQUIRED_DETAIL,
    reset_deploy_credentials_store_for_tests,
    store_deploy_credentials,
)

SESSION_CREDS = {
    "client_id": "cid-sess",
    "client_secret": "sec-sess",
    "ims_org": "ORG@AdobeOrg",
    "technical_account_id": "ta-sess@techacct.adobe.com",
}


def _manifest(rolled_back=False):
    m = {
        "property_id": "PRtest123",
        "library_id": "LBdeploy1",
        "library_extension_ids": ["EXa", "EXb"],
        "created": {
            "rules": [
                {"id": "RL1", "name": "AEP Heal - Button Click sendEvent", "scenario_id": "aep_button_click_tracking"}
            ],
            "data_elements": [
                {"id": "DE1", "name": "AEP Heal - Link Clicks XDM", "scenario_id": "aep_button_click_tracking"}
            ],
        },
        "updated": {"rules": []},
    }
    if rolled_back:
        m["rolled_back"] = True
    return m


def _completion(rolled_back=False):
    return {
        "flow": "aep_websdk_heal",
        "heal_result": {"environment": "development", "environment_id": "EN123"},
        "aep_heal_manifest": _manifest(rolled_back),
        "correlation_id": "heal-testcorr1234",
        "heal_url": "https://localhost:8443/",
    }


class _FakeConfig:
    def __init__(self, completion):
        self.id = 10
        self.project_id = 173
        self.completion_details = completion
        self.auto_tag_schema_details = json.dumps(
            {
                "client_id": "cid-123",
                "client_secret": "sec-123",
                "ims_org": "ORG@AdobeOrg",
                "company_id": "CO123",
            }
        )
        self.auto_tag_status = "completed"
        self.updated_at = None


@pytest.fixture
def rollback_harness(monkeypatch, tmp_path):
    from database import get_db
    from middleware.jwt_auth import get_current_user
    import controllers.autotag_controller as routes
    import core.heal.aep.run_logger as run_logger_module
    # Keep test log output out of the real backend/logs/ folders.
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    monkeypatch.setattr(run_logger_module, "LOGS_ROOT", tmp_path)

    fake_config = _FakeConfig(_completion())
    user = UserDB(id=1, email="rollback@test.com", name="RB", role="admin")
    # D4: rollbacks resolve the admin's per-login session credentials.
    reset_deploy_credentials_store_for_tests()
    store_deploy_credentials(user.id, SESSION_CREDS)

    fake_db = Mock()
    fake_db.get = lambda model, cid: fake_config

    class _FakeWriteSession:
        def __enter__(self):
            return fake_db

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(routes, "DatabaseSessionManager", _FakeWriteSession)
    monkeypatch.setattr(routes, "log_activity_fresh_session", lambda **kwargs: None)

    app.dependency_overrides[get_current_user] = lambda: user

    def _override_db():
        yield fake_db

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app, base_url="http://testserver") as client:
        yield client, fake_config
    app.dependency_overrides.clear()
    reset_deploy_credentials_store_for_tests()


def _post(client):
    return client.post(
        "/api/autotag/aep/rollback",
        json={"implementation_id": "impl-1", "config_id": 10, "project_id": 173},
        headers={"Authorization": f"Bearer {create_access_token(sub='1')}"},
    )


def test_rollback_completes_and_marks_manifest(rollback_harness, monkeypatch):
    import controllers.autotag_controller as routes
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    monkeypatch.setattr(
        tags_client_module,
        "get_tags_client",
        lambda **kwargs: MockTagsClient(property_id="PRtest123"),
    )
    async def fake_authenticate(self, credentials):
        return "tok-test"

    monkeypatch.setattr(routes.AutotagService, "authenticate", fake_authenticate)
    client, config = rollback_harness

    resp = _post(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["aep_rollback_status"] == "completed"
    assert body["deleted"] == {"rules": ["RL1"], "data_elements": ["DE1"]}
    # The write session persisted the rolled-back state.
    assert config.completion_details["aep_heal_manifest"]["rolled_back"] is True
    assert config.auto_tag_status == "rolled_back"


def test_rollback_always_builds_authenticated_tags_client(rollback_harness, monkeypatch):
    import controllers.autotag_controller as routes
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    client, config = rollback_harness

    captured = {}

    async def fake_authenticate(self, credentials):
        captured["auth_credentials"] = credentials
        return "tok-live-1"

    def spy_get_tags_client(**kwargs):
        captured["client_kwargs"] = kwargs
        return MockTagsClient(property_id="PRtest123")

    monkeypatch.setattr(routes.AutotagService, "authenticate", fake_authenticate)
    monkeypatch.setattr(tags_client_module, "get_tags_client", spy_get_tags_client)

    resp = _post(client)

    assert resp.status_code == 200, resp.text
    # Credentials came from the SESSION store (D4) — never the stored schema —
    # and the token was threaded. company_id (deploy context, not a secret) is
    # backfilled from the schema when the session entry lacks it.
    kwargs = captured["client_kwargs"]
    assert kwargs["access_token"] == "tok-live-1"
    assert kwargs["credentials"].api_key == "cid-sess"
    assert kwargs["service"] is not None
    assert captured["auth_credentials"].client_secret == "sec-sess"
    assert captured["auth_credentials"].company_id == "CO123"


def test_rollback_hydrates_the_session_from_the_saved_connection(rollback_harness):
    """An empty session store must NOT re-prompt a project that is already connected.

    The store is process memory: every backend restart wiped it and the credentials dialog
    reappeared mid-rollback, even though the admin had already connected Adobe (product owner,
    2026-07-14). The saved connection now hydrates the session instead.
    """
    client, config = rollback_harness
    reset_deploy_credentials_store_for_tests()

    resp = _post(client)

    assert resp.status_code != 428, resp.text


def test_rollback_without_session_or_saved_credentials_is_428(rollback_harness):
    """...but the 428 + dialog remain the fallback when nothing usable is saved either."""
    client, config = rollback_harness
    reset_deploy_credentials_store_for_tests()
    config.auto_tag_schema_details = json.dumps({"company_id": "CO123"})  # no secret material

    resp = _post(client)

    assert resp.status_code == 428
    assert resp.json()["detail"] == CREDENTIALS_REQUIRED_DETAIL
    # Nothing was rolled back.
    assert config.completion_details["aep_heal_manifest"].get("rolled_back") is not True


def test_already_rolled_back_400s_with_the_frontend_phrase(rollback_harness):
    client, config = rollback_harness
    config.completion_details = _completion(rolled_back=True)

    resp = _post(client)

    assert resp.status_code == 400
    # isAlreadyRolledBackMessage() on the frontend matches this phrase and clears the row.
    assert "already rolled back" in resp.json()["detail"]


def test_missing_manifest_400s(rollback_harness):
    client, config = rollback_harness
    config.completion_details = {"flow": "aep_websdk_heal"}

    resp = _post(client)

    assert resp.status_code == 400
    assert "nothing to roll back" in resp.json()["detail"]

"""Phase 4 (2026-07-05): per-row ("per-bulb") rollback.

Covers:
1. Engine: rolling back ONE scenario strips/deletes only that rule (by origin), keeps the
   shared XDM data element while other rules remain, flags per-item state, and leaves the
   manifest active. Rolling back the rest deletes the DE and flips the manifest.
2. Full rollback (no scenario_ids) unchanged.
3. Endpoint: scenario_ids accepted; partial persists per-item flags without flipping
   auto_tag_status; repeating the same selection 400s with the frontend's success phrase;
   finishing the remainder flips everything.
4. Service level: remove_rows_by_origin strips exactly the rows whose origin matches.
"""
import asyncio
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from middleware.jwt_auth import create_access_token
from main import app
from models import UserDB
from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.setup import run_aep_heal_fix, run_aep_heal_rollback
from core.platform.aep_websdk.tags_client import MockTagsClient


def _row(sid, selector, label="Btn"):
    return {
        "scenario_id": sid,
        "category": "Interaction Tracking Audit",
        "scenario_title": f"AEP Button Click - {label}",
        "element_metadata": {"control_label": label, "selector": selector},
    }


async def _deploy_three():
    plan = build_aep_heal_plan({}, {
        "scenario_ids": ["aep_cta_1", "aep_cta_2", "aep_cta_3"],
        "heal_rows": [
            _row("aep_cta_1", "#a"), _row("aep_cta_2", "#b"), _row("aep_cta_3", "#c"),
        ],
    })
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    assert len(manifest["created"]["rules"]) == 3
    # Shared XDM DE + the shared click-name resolver (2026-07-12).
    assert {d["name"] for d in manifest["created"]["data_elements"]} == {
        "AEP Heal - Click Name", "AEP Heal - Link Clicks XDM",
    }
    return client, manifest


async def test_partial_rollback_removes_one_rule_keeps_shared_de():
    client, manifest = await _deploy_three()
    rule_by_sid = {r["scenario_id"]: r["id"] for r in manifest["created"]["rules"]}

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    result = await run_aep_heal_rollback(
        client, manifest=manifest, property_id="PRtest123", scenario_ids=["aep_cta_2"]
    )

    assert result["partial"] is True
    assert result["remaining_active_rules"] == 2
    assert result["rolled_back"] is False
    # Strip was per-origin, only the one rule; the shared DE untouched.
    assert captured["remove_rows_by_origin"] == {
        "rules": [rule_by_sid["aep_cta_2"]], "data_elements": [],
    }
    assert result["deleted"]["rules"] == [rule_by_sid["aep_cta_2"]]
    assert result["deleted"]["data_elements"] == []
    # Book-keeping: only that rule flagged; manifest still active.
    flags = {r["scenario_id"]: bool(r.get("rolled_back")) for r in manifest["created"]["rules"]}
    assert flags == {"aep_cta_1": False, "aep_cta_2": True, "aep_cta_3": False}
    assert manifest["created"]["data_elements"][0].get("rolled_back") is None
    assert manifest["rolled_back"] is False


async def test_rolling_back_the_rest_deletes_the_de_and_completes():
    client, manifest = await _deploy_three()
    await run_aep_heal_rollback(
        client, manifest=manifest, property_id="PRtest123", scenario_ids=["aep_cta_2"]
    )
    result = await run_aep_heal_rollback(
        client, manifest=manifest, property_id="PRtest123",
        scenario_ids=["aep_cta_1", "aep_cta_3"],
    )
    assert result["partial"] is False  # nothing active remains
    assert len(result["deleted"]["rules"]) == 2
    # Last rules gone -> BOTH shared DEs (XDM + click-name resolver) go too.
    assert len(result["deleted"]["data_elements"]) == 2
    assert manifest["rolled_back"] is True


async def test_disable_failure_is_warning_not_error_when_strip_and_delete_succeed():
    """The disable step is belt-and-braces: a hiccup there (live 2026-07-12:
    Reactor 400 'no unpublished changes') must not fail an otherwise-complete
    rollback — the strip + delete removed the rule from the property."""
    client, manifest = await _deploy_three()

    async def _boom(property_id, resource_ids):
        raise RuntimeError("simulated Reactor 400 on disable")

    client.disable_resources_for_rollback = _boom
    result = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")

    assert result["errors"] == []  # run is a success
    assert any("disable" in w for w in result["warnings"])
    assert manifest["rolled_back"] is True
    assert len(result["deleted"]["rules"]) == 3


async def test_full_rollback_still_takes_the_recorded_rows_path():
    client, manifest = await _deploy_three()
    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    result = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")
    assert result["partial"] is False
    assert captured.get("remove_rows_by_origin") is None
    assert captured["remove_revision_rows"] == manifest["library_revision_rows"]
    assert manifest["rolled_back"] is True


def test_service_remove_rows_by_origin_strips_matching_rows_only(adobe_http_mock, aep_credentials):
    import httpx

    from core.deploy.orchestrator import AutotagService

    lib_rows = {"rules": [
        {"id": "REVr1", "type": "rules"},
        {"id": "REVr2", "type": "rules"},
        {"id": "REVcust", "type": "rules"},
    ]}
    origins = {"REVr1": "RL1", "REVr2": "RL2", "REVcust": "RLcust"}
    captured = {}

    def handler(request):
        url, method = str(request.url), request.method
        if "relationships/rules" in url:
            if method == "GET":
                return httpx.Response(200, json={"data": list(lib_rows["rules"])})
            if method == "DELETE":
                body = json.loads(request.content.decode() or "{}")
                captured["removed"] = body["data"]
                removed = {r["id"] for r in body["data"]}
                lib_rows["rules"] = [r for r in lib_rows["rules"] if r["id"] not in removed]
                return httpx.Response(200, json={})
        if "relationships/" in url and method == "GET":
            return httpx.Response(200, json={"data": []})
        for rev_id, origin in origins.items():
            if url.endswith(f"/rules/{rev_id}"):
                return httpx.Response(200, json={"data": {"relationships": {"origin": {"data": {"id": origin}}}}})
        if "/builds" in url:
            # POST creates the build (201); the publish sub-steps walker then POLLS it (GET, 200)
            status = 201 if method == "POST" else 200
            return httpx.Response(status, json={"data": {"id": "BLD1", "attributes": {"status": "succeeded"}}})
        if url.endswith("/environments") and method == "GET":
            # environment pinning (publish sub-steps split, 2026-07-09) lists envs before building
            return httpx.Response(200, json={"data": [{"id": "EN123", "type": "environments",
                                                       "attributes": {"name": "Development", "stage": "development"}}]})
        if "/libraries/LBshared" in url and method == "GET":
            # the AEP-rollback-disable-step work (2026-07-12) looks the library up before mutating it
            return httpx.Response(200, json={"data": {"id": "LBshared", "type": "libraries",
                                                       "attributes": {"name": "Shared Library", "state": "development"},
                                                       "relationships": {}}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    res = asyncio.run(AutotagService().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        library_id="LBshared",
        remove_rows_by_origin={"rules": ["RL2"]},
    ))
    assert res["status"] == "succeeded"
    assert captured["removed"] == [{"id": "REVr2", "type": "rules"}]
    assert {r["id"] for r in lib_rows["rules"]} == {"REVr1", "REVcust"}


# --------------------------------------------------------------------------- #
# Endpoint
# --------------------------------------------------------------------------- #
def _manifest_two_rules():
    return {
        "property_id": "PRtest123",
        "library_id": "LBdeploy1",
        "library_ownership": "existing",
        "library_extension_ids": [],
        "library_revision_rows": {"rules": ["REVa", "REVb"], "data_elements": ["REVd"]},
        "created": {
            "rules": [
                {"id": "RLa", "name": "AEP Heal - Click: A [111111]", "scenario_id": "aep_cta_1"},
                {"id": "RLb", "name": "AEP Heal - Click: B [222222]", "scenario_id": "aep_cta_2"},
            ],
            "data_elements": [
                {"id": "DE1", "name": "AEP Heal - Link Clicks XDM", "scenario_id": "aep_cta_1"}
            ],
        },
        "updated": {"rules": []},
    }


class _FakeConfig:
    def __init__(self):
        self.id = 11
        self.project_id = 181
        self.completion_details = {
            "flow": "aep_websdk_heal",
            "heal_result": {"environment": "development", "environment_id": "EN123"},
            "aep_heal_manifest": _manifest_two_rules(),
            "correlation_id": "heal-partial-test",
        }
        self.auto_tag_schema_details = "{}"
        self.auto_tag_status = "completed"
        self.updated_at = None


@pytest.fixture
def partial_harness(monkeypatch, tmp_path):
    from database import get_db
    from middleware.jwt_auth import get_current_user
    import controllers.autotag_controller as routes
    import core.heal.aep.run_logger as run_logger_module
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    monkeypatch.setattr(run_logger_module, "LOGS_ROOT", tmp_path)
    monkeypatch.setattr(
        tags_client_module,
        "get_tags_client",
        lambda **kwargs: MockTagsClient(property_id="PRtest123"),
    )

    async def fake_authenticate(self, credentials):
        return "tok-test"

    monkeypatch.setattr(routes.AutotagService, "authenticate", fake_authenticate)

    fake_config = _FakeConfig()
    user = UserDB(id=1, email="p4@test.com", name="P4", role="admin")
    # D4: rollbacks resolve the admin's per-login session credentials.
    from core.governance.deploy_credentials_session import (
        reset_deploy_credentials_store_for_tests,
        store_deploy_credentials,
    )

    reset_deploy_credentials_store_for_tests()
    store_deploy_credentials(
        user.id,
        {"client_id": "cid-sess", "client_secret": "sec-sess", "ims_org": "ORG@AdobeOrg"},
    )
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


def _post(client, scenario_ids=None):
    return client.post(
        "/api/autotag/aep/rollback",
        json={
            "implementation_id": "impl-p4", "config_id": 11, "project_id": 181,
            "scenario_ids": scenario_ids or [],
        },
        headers={"Authorization": f"Bearer {create_access_token(sub='1')}"},
    )


def test_endpoint_partial_rollback_flow(partial_harness):
    client, config = partial_harness

    # 1) Roll back ONE of two rules.
    resp = _post(client, ["aep_cta_2"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["partial"] is True
    assert body["remaining_active_rules"] == 1
    m = config.completion_details["aep_heal_manifest"]
    created = m.get("created")
    created_rules = (
        [r for r in created if isinstance(r, dict) and str(r.get("type") or "rule") in ("rule", "rules")]
        if isinstance(created, list)
        else list((created or {}).get("rules") or [])
    )
    flags = {r["scenario_id"]: bool(r.get("rolled_back")) for r in created_rules}
    assert flags == {"aep_cta_1": False, "aep_cta_2": True}
    assert not m.get("rolled_back")
    assert config.auto_tag_status == "completed"  # deploy still active

    # 2) Same selection again -> the frontend's "already rolled back" success phrase.
    resp2 = _post(client, ["aep_cta_2"])
    assert resp2.status_code == 400
    assert "already rolled back" in resp2.json()["detail"]

    # 3) Roll back the remainder -> DE goes, everything flips.
    resp3 = _post(client, ["aep_cta_1"])
    assert resp3.status_code == 200, resp3.text
    assert resp3.json()["partial"] is False
    m = config.completion_details["aep_heal_manifest"]
    assert m["rolled_back"] is True
    assert config.auto_tag_status == "rolled_back"


def test_endpoint_unknown_scenarios_degrade_to_full_rollback(partial_harness):
    client, config = partial_harness
    # Selection not a subset of this deploy's rules (e.g. legacy grouped deploy):
    resp = _post(client, ["aep_cta_999"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["partial"] is False
    assert config.completion_details["aep_heal_manifest"]["rolled_back"] is True
    assert config.auto_tag_status == "rolled_back"

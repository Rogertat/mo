"""Heal Preview (Phase 4 "Preview first", WBS 10.1/10.2) — preview-then-apply guarantees.

Covers the three promises the feature makes:
1. The preview WRITES NOTHING to Adobe — structurally (ReadOnlyTagsClient raises on any
   mutating call) and observably (only find_* lookups reach the client; the config row is
   untouched, so Cancel provably leaves the property exactly as it was).
2. The plan shown IS the plan applied — plan_fingerprint verified by the trigger (409 on
   mismatch, nothing consumed or stamped) and the verified plan object threaded through
   execute_implementation verbatim into completion_details.heal_plan.
3. The preview respects the D4 gate — per-login session credentials only (428 when absent),
   admin-only (403 for editor/viewer).

Uses app.dependency_overrides (never patch() a Depends — see CLAUDE.md).
"""
import json
from types import SimpleNamespace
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
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.preview import (
    ReadOnlyTagsClient,
    build_aep_heal_preview,
    plan_fingerprint,
)
from core.platform.aep_websdk.rules import CLICK_NAME_DATA_ELEMENT

SESSION_CREDS = {
    "client_id": "cid-sess",
    "client_secret": "sec-sess",
    "ims_org": "ORG@AdobeOrg",
    "technical_account_id": "ta-sess@techacct.adobe.com",
}


# --------------------------------------------------------------------------- #
# plan_fingerprint
# --------------------------------------------------------------------------- #

def test_plan_fingerprint_is_stable_and_input_sensitive():
    plan_a = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    plan_b = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    plan_c = build_aep_heal_plan({}, {"scenario_ids": ["aep_page_view"]})

    assert plan_fingerprint(plan_a) == plan_fingerprint(plan_b)
    assert plan_fingerprint(plan_a) != plan_fingerprint(plan_c)
    # Keys outside the deploy-relevant set (e.g. the stamped fingerprint itself) don't
    # change the hash — the trigger stamps the plan after verifying it.
    stamped = dict(plan_a)
    stamped["preview_fingerprint"] = plan_fingerprint(plan_a)
    assert plan_fingerprint(stamped) == plan_fingerprint(plan_a)


# --------------------------------------------------------------------------- #
# ReadOnlyTagsClient — the structural no-writes guard
# --------------------------------------------------------------------------- #

def test_readonly_client_allows_finds_and_blocks_everything_else():
    class _Inner:
        is_mock = True
        mode = "mock"

        async def find_websdk_extension(self, property_id):
            return {"extension_id": "EXro"}

        async def create_websdk_rule(self, *a, **k):  # pragma: no cover - must never run
            raise AssertionError("write reached the inner client")

    guard = ReadOnlyTagsClient(_Inner())
    assert guard.is_mock is True
    assert guard.mode == "mock"
    assert callable(guard.find_websdk_extension)
    for blocked in (
        "create_websdk_rule",
        "create_xdm_data_element",
        "create_click_name_data_element",
        "create_scroll_percent_data_element",
        "create_search_term_data_element",
        "build_and_publish",
        "delete_resources",
        "correct_firing_rule",
        "disable_resources_for_rollback",
        "restore_firing_rule",
        "install_websdk_extension",
        "ensure_property",
    ):
        with pytest.raises(RuntimeError, match="read-only"):
            getattr(guard, blocked)


def test_readonly_tags_client_mode_works_with_live_inner():
    from core.heal.aep.preview import ReadOnlyTagsClient
    from core.platform.aep_websdk.execution_mode import resolve_execution_mode, LIVE

    class _Live:
        mode = "live"
        is_mock = False

    guard = ReadOnlyTagsClient(_Live())
    assert guard.mode == "live"
    assert guard.is_mock is False
    assert resolve_execution_mode(tags_client=guard) == LIVE
    with pytest.raises(RuntimeError, match="read-only"):
        getattr(guard, "create_websdk_rule")


# --------------------------------------------------------------------------- #
# build_aep_heal_preview — classification
# --------------------------------------------------------------------------- #

class _StubFinderClient:
    """find_* only; records every attribute the preview asks for."""

    is_mock = True

    def __init__(self, existing_de_names=(), extension_id="EXfound1"):
        self.calls = []
        self._existing = set(existing_de_names)
        self._extension_id = extension_id

    async def find_websdk_extension(self, property_id):
        self.calls.append("find_websdk_extension")
        return {"extension_id": self._extension_id} if self._extension_id else {}

    async def find_xdm_data_element(self, property_id, name):
        self.calls.append("find_xdm_data_element")
        if name in self._existing:
            return {"data_element_id": f"DEexisting-{len(self._existing)}", "name": name}
        return {}


async def test_preview_classifies_create_reuse_and_already_healed():
    plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_button_click_tracking", "aep_page_view"]}
    )
    # The click rule is still active from an earlier heal; the page-view rule is new.
    manifest = {
        "created": {
            "rules": [
                {"id": "RL1", "name": "AEP Heal - Button Click sendEvent", "rolled_back": False},
                {"id": "RL0", "name": "AEP Heal - Old Rolled Back", "rolled_back": True},
            ],
            "data_elements": [],
        }
    }
    client = _StubFinderClient(existing_de_names={"AEP Heal - Page View XDM"})

    preview = await build_aep_heal_preview(
        ReadOnlyTagsClient(client),
        heal_plan=plan,
        manifest=manifest,
        property_id="PRtest123",
        environment="staging",
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="dataset-1",
        schema_id="https://ns.adobe.com/x/schemas/s1",
    )

    actions = {item["name"]: item["action"] for item in preview["rules"]}
    assert actions["AEP Heal - Button Click sendEvent"] == "skip_already_healed"
    assert actions["AEP Heal - Page View sendEvent"] == "create"

    de_actions = {item["name"]: item["action"] for item in preview["data_elements"]}
    assert de_actions["AEP Heal - Page View XDM"] == "reuse_existing"
    # The click fix rides the click-name resolver token → the shared DE is in the plan.
    assert de_actions["AEP Heal - Link Clicks XDM"] == "create"
    assert de_actions[CLICK_NAME_DATA_ELEMENT] == "create"

    assert preview["extension"]["action"] == "reuse_existing"
    assert preview["extension"]["extension_id"] == "EXfound1"
    assert preview["datastream_binding"]["will_bind"] is True
    assert preview["mode"] == "simulated"
    assert preview["nothing_to_do"] is False
    assert preview["preview_fingerprint"] == plan_fingerprint(plan)
    # Every plan/summary line is set (the dialog renders these verbatim).
    assert preview["headline"]
    assert all(item["summary"] for item in preview["rules"] + preview["data_elements"])
    # Read-only: the preview asked ONLY for find_* lookups.
    assert set(client.calls) == {"find_websdk_extension", "find_xdm_data_element"}


async def test_preview_nothing_to_do_when_plan_has_no_fixes():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_tracking_stability"]})
    assert plan["fixes"] == []

    preview = await build_aep_heal_preview(
        ReadOnlyTagsClient(_StubFinderClient()),
        heal_plan=plan,
        manifest=None,
        property_id="PRtest123",
    )

    assert preview["nothing_to_do"] is True
    assert preview["rules"] == []
    assert preview["skipped_scenarios"] == ["aep_tracking_stability"]
    assert "no changes" in preview["headline"]


async def test_preview_nothing_to_do_when_everything_is_already_healed():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = {
        "created": {
            "rules": [
                {"id": "RL1", "name": "AEP Heal - Button Click sendEvent", "rolled_back": False}
            ],
            "data_elements": [],
        }
    }

    preview = await build_aep_heal_preview(
        ReadOnlyTagsClient(_StubFinderClient()),
        heal_plan=plan,
        manifest=manifest,
        property_id="PRtest123",
    )

    assert preview["nothing_to_do"] is True
    assert [item["action"] for item in preview["rules"]] == ["skip_already_healed"]
    # No new rules → nothing gets published.
    assert "left untouched" in preview["library"]["summary"]


async def test_preview_warns_when_dataset_is_missing():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_page_view"]})

    preview = await build_aep_heal_preview(
        ReadOnlyTagsClient(_StubFinderClient()),
        heal_plan=plan,
        manifest=None,
        property_id="PRtest123",
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="",
    )

    assert preview["datastream_binding"]["will_bind"] is False
    assert preview["datastream_binding"].get("warning") is True
    assert "Save Configuration" in preview["datastream_binding"]["summary"]


async def test_preview_reports_simulated_mode_and_blocks_live_bind():
    from core.platform.aep_websdk.aep_client import MockAEPClient

    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_page_view"]})
    preview = await build_aep_heal_preview(
        ReadOnlyTagsClient(_StubFinderClient()),
        heal_plan=plan,
        manifest=None,
        property_id="PRtest123",
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="dataset-1",
        schema_id="https://ns.adobe.com/x/schemas/s1",
        aep_client=MockAEPClient(),
    )

    assert preview["mode"] == "simulated"
    assert preview["live_binding_blocked"] is True
    assert preview["datastream_binding"]["mode"] == "simulated"
    assert preview["datastream_binding"].get("live_required_error")


# --------------------------------------------------------------------------- #
# Endpoint harness (mirrors test_aep_rollback_endpoint)
# --------------------------------------------------------------------------- #

class _FakeConfig:
    def __init__(self):
        self.id = 10
        self.project_id = 173
        self.implementation_id = None
        self.auto_tag_status = "completed"
        self.error_details = None
        self.updated_at = None
        self.completion_details = {
            "flow": "aep_websdk_heal",
            "aep_heal_manifest": {
                "property_id": "PRtest123",
                "created": {"rules": [], "data_elements": []},
                "updated": {"rules": []},
            },
        }
        self.auto_tag_schema_details = json.dumps(
            {
                "client_id": "cid-123",
                "client_secret": "sec-123",
                "ims_org": "ORG@AdobeOrg",
                "company_id": "CO123",
                "property_id": "PRtest123",
                "aep_schema_id": "https://ns.adobe.com/x/schemas/s1",
                "aep_schema_version": "1.0",
                "aep_dataset_id": "dataset-1",
                "aep_tenant": "_testtenant",
                "datastream_id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
                "x_sandbox_name": "xerago3",
                "publish_environment_id": "EN123",
            }
        )
        self.auto_tag_project_details = json.dumps({"project_title": "Preview Test"})


@pytest.fixture
def preview_harness(monkeypatch):
    from database import get_db
    from middleware.jwt_auth import get_current_user
    import controllers.autotag_controller as routes

    fake_config = _FakeConfig()
    user = UserDB(id=1, email="admin@test.com", name="Admin", role="admin")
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

    state = {"user": user}
    app.dependency_overrides[get_current_user] = lambda: state["user"]

    def _override_db():
        yield fake_db

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app, base_url="http://testserver") as client:
        yield client, fake_config, state
    app.dependency_overrides.clear()
    reset_deploy_credentials_store_for_tests()


def _preview_body():
    return {
        "config_id": 10,
        "project_id": 173,
        "issue_types": ["Click"],
        "categories": ["Click Interactions"],
        "scenario_ids": ["aep_button_click_tracking"],
        "row_keys": ["url::row1"],
        "heal_rows": [],
        "publish_environment": "staging",
    }


def _auth_headers():
    return {"Authorization": f"Bearer {create_access_token(sub='1')}"}


def _post_preview(client, body=None):
    return client.post(
        "/api/autotag/aep/heal-preview", json=body or _preview_body(), headers=_auth_headers()
    )


class _RecordingClient(_StubFinderClient):
    pass


def _patch_live_lookups(monkeypatch, client_holder):
    import controllers.autotag_controller as routes
    import core.platform.aep_websdk.tags_client as tags_client_module

    async def fake_authenticate(self, credentials):
        client_holder["auth_credentials"] = credentials
        return "tok-preview"

    def fake_get_tags_client(**kwargs):
        client_holder["client_kwargs"] = kwargs
        return client_holder["client"]

    monkeypatch.setattr(routes.AutotagService, "authenticate", fake_authenticate)
    monkeypatch.setattr(tags_client_module, "get_tags_client", fake_get_tags_client)


def test_preview_endpoint_returns_plan_and_touches_nothing(preview_harness, monkeypatch):
    client, config, _ = preview_harness
    holder = {"client": _RecordingClient(existing_de_names={"AEP Heal - Link Clicks XDM"})}
    _patch_live_lookups(monkeypatch, holder)
    status_before = config.auto_tag_status
    impl_before = config.implementation_id
    completion_before = json.dumps(config.completion_details, sort_keys=True, default=str)

    resp = _post_preview(client)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    expected_plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_button_click_tracking"]}
    )
    assert body["preview_fingerprint"] == plan_fingerprint(expected_plan)
    assert body["property_id"] == "PRtest123"
    assert [r["action"] for r in body["rules"]] == ["create"]
    assert body["nothing_to_do"] is False
    # D4: session credentials were used for the IMS login.
    assert holder["auth_credentials"].client_secret == "sec-sess"
    # Read-only: only find_* lookups reached the client…
    assert set(holder["client"].calls) <= {"find_websdk_extension", "find_xdm_data_element"}
    # …and the config row is byte-identical: previewing (or cancelling after a preview)
    # provably changes nothing.
    assert config.auto_tag_status == status_before
    assert config.implementation_id == impl_before
    assert json.dumps(config.completion_details, sort_keys=True, default=str) == completion_before


def test_preview_hydrates_the_session_from_the_saved_connection(preview_harness, monkeypatch):
    """An empty session store must NOT re-prompt a project that is already connected.

    The store lives in process memory, so every backend restart wiped it and the credentials
    dialog reappeared even though the admin had already connected Adobe and those same secrets
    sit in the config's saved schema (product owner, 2026-07-14). Heal/rollback are admin-only
    and that admin can read the connection anyway, so re-typing bought nothing.
    """
    client, config, _ = preview_harness
    reset_deploy_credentials_store_for_tests()
    holder = {"client": _RecordingClient(existing_de_names=set())}
    _patch_live_lookups(monkeypatch, holder)

    resp = _post_preview(client)

    assert resp.status_code == 200, resp.text
    # ...and it ran with the SAVED connection's credentials, not a typed session entry.
    assert holder["auth_credentials"].api_key == "cid-123"
    assert holder["auth_credentials"].client_secret == "sec-123"


def test_preview_without_session_or_saved_credentials_is_428(preview_harness):
    """...but the 428 + dialog remain the fallback when nothing usable is saved either."""
    client, config, _ = preview_harness
    reset_deploy_credentials_store_for_tests()
    config.auto_tag_schema_details = json.dumps(
        {"company_id": "CO123", "property_id": "PRtest123"}  # no secret material
    )

    resp = _post_preview(client)

    assert resp.status_code == 428
    assert resp.json()["detail"] == CREDENTIALS_REQUIRED_DETAIL


def test_preview_endpoint_is_admin_only(preview_harness):
    client, config, state = preview_harness
    for role in ("editor", "viewer"):
        state["user"] = UserDB(id=1, email=f"{role}@test.com", name=role, role=role)
        resp = _post_preview(client)
        assert resp.status_code == 403, f"{role}: {resp.text}"


def test_preview_endpoint_config_project_mismatch_400(preview_harness, monkeypatch):
    client, config, _ = preview_harness
    holder = {"client": _RecordingClient()}
    _patch_live_lookups(monkeypatch, holder)
    body = _preview_body()
    body["project_id"] = 999

    resp = _post_preview(client, body)

    assert resp.status_code == 400
    assert "mismatch" in resp.json()["detail"].lower()


# --------------------------------------------------------------------------- #
# Trigger + fingerprint: 409 on drift, plan threaded verbatim on match
# --------------------------------------------------------------------------- #

def _trigger_body(fingerprint=None):
    body = _preview_body()
    if fingerprint is not None:
        body["preview_fingerprint"] = fingerprint
    return body


def _post_trigger(client, body):
    return client.post(
        "/api/autotag/aep/trigger-implementation", json=body, headers=_auth_headers()
    )


def test_trigger_with_stale_fingerprint_409s_and_stamps_nothing(preview_harness, monkeypatch):
    import controllers.autotag_controller as routes

    client, config, _ = preview_harness
    started = []
    monkeypatch.setattr(
        routes,
        "HealOrchestrator",
        lambda: SimpleNamespace(start_heal=lambda **kwargs: started.append(kwargs)),
    )

    resp = _post_trigger(client, _trigger_body("not-the-real-fingerprint"))

    assert resp.status_code == 409
    assert "previewed" in resp.json()["detail"]
    # Nothing was stamped, dispatched, or consumed.
    assert config.auto_tag_status == "completed"
    assert config.implementation_id is None
    assert started == []


def test_trigger_with_matching_fingerprint_threads_the_previewed_plan(preview_harness, monkeypatch):
    import controllers.autotag_controller as routes

    client, config, _ = preview_harness
    started = []
    monkeypatch.setattr(
        routes,
        "HealOrchestrator",
        lambda: SimpleNamespace(start_heal=lambda **kwargs: started.append(kwargs)),
    )

    expected_plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    fingerprint = plan_fingerprint(expected_plan)

    resp = _post_trigger(client, _trigger_body(fingerprint))

    assert resp.status_code == 200, resp.text
    assert len(started) == 1
    threaded = started[0]["config"]["heal_context"]["preview_plan"]
    # The plan the deploy will run is the endpoint-verified plan — same fingerprint, same
    # fixes — with the fingerprint stamped for the completion_details audit trail.
    assert threaded["preview_fingerprint"] == fingerprint
    assert plan_fingerprint(threaded) == fingerprint
    assert [f["rule_name"] for f in threaded["fixes"]] == [
        f["rule_name"] for f in expected_plan["fixes"]
    ]


def test_trigger_without_fingerprint_keeps_legacy_behavior(preview_harness, monkeypatch):
    import controllers.autotag_controller as routes

    client, config, _ = preview_harness
    started = []
    monkeypatch.setattr(
        routes,
        "HealOrchestrator",
        lambda: SimpleNamespace(start_heal=lambda **kwargs: started.append(kwargs)),
    )

    resp = _post_trigger(client, _trigger_body())

    assert resp.status_code == 200, resp.text
    assert len(started) == 1
    assert "preview_plan" not in started[0]["config"]["heal_context"]


def test_trigger_without_fingerprint_rejected_when_preview_required(
    preview_harness, monkeypatch
):
    """Stage B: AEP_HEAL_PREVIEW_REQUIRED rejects direct apply without fingerprint."""
    import controllers.autotag_controller as routes

    client, config, _ = preview_harness
    started = []
    monkeypatch.setenv("AEP_HEAL_PREVIEW_REQUIRED", "true")
    monkeypatch.setattr(
        routes,
        "HealOrchestrator",
        lambda: SimpleNamespace(start_heal=lambda **kwargs: started.append(kwargs)),
    )

    resp = _post_trigger(client, _trigger_body())

    assert resp.status_code == 400
    assert "preview fingerprint" in resp.json()["detail"].lower()
    assert started == []
    assert config.auto_tag_status == "completed"


def test_approval_replay_without_fingerprint_regenerates_plan(
    preview_harness, monkeypatch
):
    """Approval replay regenerates preview_plan server-side (no frontend fingerprint)."""
    import controllers.autotag_controller as routes
    from core.heal.aep.preview import plan_fingerprint

    client, config, _ = preview_harness
    started = []
    monkeypatch.setenv("AEP_HEAL_PREVIEW_REQUIRED", "true")
    monkeypatch.setattr(
        routes,
        "HealOrchestrator",
        lambda: SimpleNamespace(start_heal=lambda **kwargs: started.append(kwargs)),
    )
    monkeypatch.setattr(
        routes,
        "consume_approved_request",
        lambda *args, **kwargs: SimpleNamespace(id=99),
    )

    body = _trigger_body()
    body["deploy_request_id"] = 99
    resp = _post_trigger(client, body)

    assert resp.status_code == 200, resp.text
    assert len(started) == 1
    threaded = started[0]["config"]["heal_context"]["preview_plan"]
    assert threaded["preview_fingerprint"] == plan_fingerprint(threaded)


# --------------------------------------------------------------------------- #
# execute_implementation applies the previewed plan verbatim (plan shown == plan applied)
# --------------------------------------------------------------------------- #

class _FakeOrchestratorConfig:
    def __init__(self):
        self.auto_tag_status = None
        self.rules_count = None
        self.data_elements_count = None
        self.completion_details = None
        self.implementation_results = None
        self.implementation_logs = None
        self.updated_at = None


class _FakeOrchestratorDb:
    def __init__(self, config):
        self._config = config

    def get(self, _model, _config_id):
        return self._config

    def add(self, _obj):
        return None


async def test_execute_implementation_applies_the_previewed_plan_verbatim(monkeypatch, tmp_path):
    import core.deploy.orchestrator as orchestrator_module
    import core.heal.aep.run_logger as run_logger_module
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    monkeypatch.setattr(
        tags_client_module,
        "get_tags_client",
        lambda **kwargs: MockTagsClient(property_id="PRtest123"),
    )
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setattr(run_logger_module, "LOGS_ROOT", tmp_path)

    async def fake_update_step_status(*args, **kwargs):
        return None

    async def fake_authenticate(self, credentials):
        return "test-token"

    fake_config = _FakeOrchestratorConfig()

    class _FakeSessionManager:
        def __enter__(self):
            return _FakeOrchestratorDb(fake_config)

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(orchestrator_module, "update_step_status", fake_update_step_status)
    monkeypatch.setattr(orchestrator_module.AutotagService, "authenticate", fake_authenticate)
    monkeypatch.setattr(
        orchestrator_module.AutotagService,
        "_get_config_data",
        lambda self, cfg: {"project_domain_url": "https://site.example"},
    )
    monkeypatch.setattr(orchestrator_module, "DatabaseSessionManager", _FakeSessionManager)

    class FakeLiveAEPClient:
        mode = "live"
        is_mock = False

        async def bind_datastream_dataset(self, datastream_id, dataset_id, schema_id=""):
            return {"bound": True, "datastream_id": datastream_id, "dataset_id": dataset_id}

    async def fake_resolve_aep_client(*args, **kwargs):
        return FakeLiveAEPClient()

    monkeypatch.setattr(
        "core.platform.aep_websdk.aep_client.resolve_aep_client", fake_resolve_aep_client
    )

    # The plan exactly as the preview computed (and the trigger verified + stamped) it.
    previewed_plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    previewed_plan["preview_fingerprint"] = plan_fingerprint(previewed_plan)

    request = SimpleNamespace(
        xdr_config={"aep_websdk_heal": "aep web sdk heal"},
        heal_context={
            "scenario_ids": ["aep_button_click_tracking"],
            "publish_environment": "development",
            "publish_environment_id": "EN123",
            "aep_schema_id": "https://ns.adobe.com/x/schemas/heal-test",
            "aep_schema_version": "1.0",
            "aep_dataset_id": "dataset-heal-test",
            "datastream_id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
            "aep_sandbox_name": "xerago3",
            "preview_plan": previewed_plan,
        },
        report_suite_dev="",
        report_suite_staging="",
        report_suite_prod="",
        credentials=SimpleNamespace(api_key="k", client_secret="s", ims_org="org@AdobeOrg"),
        existing_property_id="PRtest123",
        healed_by_email="tester@example.com",
        healed_by_user_id=1,
    )

    await orchestrator_module.execute_implementation("impl-preview-1", request, config_id=7)

    persisted_plan = fake_config.completion_details["heal_plan"]
    # The applied plan IS the previewed object: fingerprint stamp intact, content identical.
    assert persisted_plan["preview_fingerprint"] == previewed_plan["preview_fingerprint"]
    assert plan_fingerprint(persisted_plan) == plan_fingerprint(previewed_plan)
    assert persisted_plan["fixes"] == previewed_plan["fixes"]
    # And the deploy executed exactly those fixes — the manifest's created rules carry the
    # previewed rule names. Storage is the canonical §13.5 shape (created = flat list since
    # develop's step3 refactor), so read it the way every consumer must: via as_nested_buckets.
    from core.heal.manifest import as_nested_buckets

    created_rules = as_nested_buckets(
        fake_config.completion_details["aep_heal_manifest"],
        field="created",
        platform="aep_websdk",
    )["rules"]
    assert [r["name"] for r in created_rules] == [
        f["rule_name"] for f in previewed_plan["fixes"]
    ]
    # The temporary threading key never leaks into the persisted heal context.
    manifest_ctx = fake_config.completion_details["aep_heal_manifest"].get("heal_context") or {}
    assert "preview_plan" not in manifest_ctx

    # This execute_implementation branch performs the heal APPLY + publish only.
    # Runtime verification is deferred/handled elsewhere, so we must never persist
    # "verified" without evidence.
    assert fake_config.completion_details["aep_heal_manifest"]["status"] == "published_unverified"

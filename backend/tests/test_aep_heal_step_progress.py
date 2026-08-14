"""Fix 2 (2026-07-05): the AEP heal must drive the REAL progress steps, not the cloud list.

Covers the three pieces that made the UI dialog stick at 8%:
1. ``run_aep_heal_fix`` now reports data_element/rule steps (it only reported
   extension/library_build before, and nobody listened).
2. ``execute_implementation`` initializes the SHORT heal step list (not the 12-step
   from-scratch cloud list) and threads an ``on_step`` into the heal engine.
3. On success the heal branch finalizes ``implementation_results`` (status=completed,
   implementation_finalized=True) so the frontend poll can ever say "done".

All mock-only; no Adobe calls.
"""
import json
from types import SimpleNamespace

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.setup import run_aep_heal_fix
from core.platform.aep_websdk.tags_client import MockTagsClient


async def _run_with_recorder(plan, manifest):
    events = []

    async def on_step(step_id, status, result=None):
        events.append((step_id, status, result or {}))

    client = MockTagsClient(property_id="PRtest123")
    result = await run_aep_heal_fix(
        client, heal_plan=plan, manifest=manifest, property_id="PRtest123", on_step=on_step
    )
    return events, result


async def test_run_aep_heal_fix_reports_every_heal_step():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])

    events, _ = await _run_with_recorder(plan, manifest)

    # The publish row is split into sub-steps; MockTagsClient emits the same phase
    # sequence the live publish reports, so every sub-step advances running -> completed.
    # Click-riding heals create TWO data elements: the XDM payload DE and the click-name
    # resolver DE (2026-07-13 fix — adopt-by-name was serving stale payloads and image-only
    # links sent an empty beacon name), hence the data_element step appears twice.
    assert [(sid, status) for sid, status, _ in events] == [
        ("extension", "running"),
        ("extension", "completed"),
        ("data_element", "running"),
        ("data_element", "completed"),
        ("data_element", "running"),
        ("data_element", "completed"),
        ("rule", "running"),
        ("rule", "completed"),
        ("library_prepare", "running"),
        ("library_prepare", "completed"),
        ("library_revisions", "running"),
        ("library_revisions", "completed"),
        ("library_attach", "running"),
        ("library_attach", "completed"),
        ("library_build", "running"),
        ("library_build", "completed"),
    ]
    by_key = {(sid, status): payload for sid, status, payload in events}
    assert by_key[("data_element", "completed")]["data_element_id"].startswith("DE")
    assert by_key[("rule", "completed")]["rule_id"].startswith("RL")


async def test_correct_firing_fix_reports_the_rule_step():
    # Tier-2 corrections touch an existing rule — the dialog's "rule" step must still advance.
    plan = {
        "fixes": [
            {
                "scenario_id": "aep_duplicate_events",
                "fix_type": "correct_firing",
                "rule_name": "Existing Rule",
                "correction": "dedupe",
            }
        ]
    }
    manifest = new_adobe_deploy_manifest()

    events, result = await _run_with_recorder(plan, manifest)

    step_keys = [(sid, status) for sid, status, _ in events]
    assert ("rule", "running") in step_keys
    assert ("rule", "completed") in step_keys
    assert ("data_element", "running") not in step_keys  # no DE is created for Tier-2
    assert result["applied"][0]["fix_type"] == "correct_firing"


class _FakeConfig:
    def __init__(self):
        self.auto_tag_status = None
        self.rules_count = None
        self.data_elements_count = None
        self.completion_details = None
        self.implementation_results = None
        self.implementation_logs = None
        self.updated_at = None


class _FakeDb:
    def __init__(self, config):
        self._config = config

    def get(self, _model, _config_id):
        return self._config

    def add(self, _obj):
        return None

    def commit(self):
        return None


async def test_execute_implementation_heal_branch_uses_short_steps_and_finalizes(monkeypatch, tmp_path):
    import core.deploy.orchestrator  # noqa: F401 - binds the core package for the setattr targets below
    import core.deploy.orchestrator as autotag_main
    import core.heal.aep.run_logger as run_logger_module
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    # Factory is live-only; unit tests inject MockTagsClient directly.
    monkeypatch.setattr(
        tags_client_module,
        "get_tags_client",
        lambda **kwargs: MockTagsClient(property_id="PRtest123"),
    )
    # Keep test log output out of the real backend/logs/ folders.
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    monkeypatch.setattr(run_logger_module, "LOGS_ROOT", tmp_path)

    recorded = {"initial_steps": None, "updates": []}

    async def fake_update_step_status(
        config_id, implementation_id, step_index, status, result=None, error=None, initial_steps=None
    ):
        if initial_steps is not None:
            recorded["initial_steps"] = [s.id for s in initial_steps]
        else:
            recorded["updates"].append((step_index, status.value))

    async def fake_authenticate(self, credentials):
        return "test-token"

    fake_config = _FakeConfig()

    class _FakeSessionManager:
        def __enter__(self):
            return _FakeDb(fake_config)

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(autotag_main, "update_step_status", fake_update_step_status)
    monkeypatch.setattr(core.deploy.orchestrator.AutotagService, "authenticate", fake_authenticate)
    monkeypatch.setattr(
        core.deploy.orchestrator.AutotagService, "_get_config_data", lambda self, cfg: {"project_domain_url": "https://site.example"}
    )
    monkeypatch.setattr(autotag_main, "DatabaseSessionManager", _FakeSessionManager)

    class FakeLiveAEPClient:
        """Live-flagged AEP client for this test.

        The test asserts heal progress wiring; it should not be blocked by strict-live
        binding safety checks (those are covered by separate unit tests).
        """

        mode = "live"
        is_mock = False

        async def bind_datastream_dataset(self, datastream_id, dataset_id, schema_id=""):
            return {"bound": True, "datastream_id": datastream_id, "dataset_id": dataset_id}

    async def fake_resolve_aep_client(*args, **kwargs):
        return FakeLiveAEPClient()

    monkeypatch.setattr("core.platform.aep_websdk.aep_client.resolve_aep_client", fake_resolve_aep_client)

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
        },
        report_suite_dev="",
        report_suite_staging="",
        report_suite_prod="",
        credentials=SimpleNamespace(api_key="k", client_secret="s", ims_org="org@AdobeOrg"),
        existing_property_id="PRtest123",
        # the approval-gate work stamps the actor on every heal run
        healed_by_email="tester@example.com",
        healed_by_user_id=1,
    )

    await core.deploy.orchestrator.execute_implementation("impl-test-1", request, config_id=7)

    # The heal shows its OWN short step list — not the 12-step from-scratch cloud list.
    # The publish row is split into prepare/revisions/attach/build sub-steps.
    assert recorded["initial_steps"] == [
        "auth",
        "datastream_bind",
        "extension",
        "data_element",
        "rule",
        "library_prepare",
        "library_revisions",
        "library_attach",
        "library_build",
    ]

    # Every heal step advanced through running → completed (auth first, then the engine's).
    assert recorded["updates"][:2] == [(0, "running"), (0, "completed")]
    completed_indices = [i for i, s in recorded["updates"] if s == "completed"]
    assert set(completed_indices) == {0, 1, 2, 3, 4, 5, 6, 7, 8}

    # Success finalizes the poll payload: status completed + finalized (the stuck-at-8% bug
    # was exactly this never happening).
    impl_results = json.loads(fake_config.implementation_results)
    assert impl_results["implementation_id"] == "impl-test-1"
    assert impl_results["status"] == "completed"
    assert impl_results["implementation_finalized"] is True

    # And the rollback contract still holds: the manifest is persisted for /aep/rollback.
    assert fake_config.completion_details["flow"] == "aep_websdk_heal"
    stored_manifest = fake_config.completion_details["aep_heal_manifest"]
    created = stored_manifest["created"]
    if isinstance(created, list):
        assert any(str(item.get("type") or "") in ("rule", "rules") for item in created)
    else:
        assert created["rules"]
    assert fake_config.auto_tag_status == "completed"


async def test_execute_implementation_provisions_xdm_schema_when_missing(monkeypatch, tmp_path):
    """App Integrations–seeded configs have no aep_schema_id; heal must create the stack."""
    import core.deploy.orchestrator  # noqa: F401
    import core.deploy.orchestrator as autotag_main
    import core.heal.aep.run_logger as run_logger_module
    import core.platform.aep_websdk.tags_client as tags_client_module
    from core.platform.aep_websdk.tags_client import MockTagsClient

    monkeypatch.setattr(
        tags_client_module,
        "get_tags_client",
        lambda **kwargs: MockTagsClient(property_id="PRtest123"),
    )
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")
    monkeypatch.setattr(run_logger_module, "LOGS_ROOT", tmp_path)

    async def fake_update_step_status(*args, **kwargs):
        return None

    async def fake_authenticate(self, credentials):
        return "test-token"

    fake_config = _FakeConfig()
    fake_config.auto_tag_schema_details = json.dumps(
        {
            "client_id": "cid",
            "property_id": "PRtest123",
            "x_sandbox_name": "xerago3",
            "datastream_id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
        }
    )

    class _FakeSessionManager:
        def __enter__(self):
            return _FakeDb(fake_config)

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(autotag_main, "update_step_status", fake_update_step_status)
    monkeypatch.setattr(core.deploy.orchestrator.AutotagService, "authenticate", fake_authenticate)
    monkeypatch.setattr(
        core.deploy.orchestrator.AutotagService,
        "_get_config_data",
        lambda self, cfg: {
            "project_title": "Xerabankaep",
            "project_domain_url": "https://site.example",
        },
    )
    monkeypatch.setattr(autotag_main, "DatabaseSessionManager", _FakeSessionManager)

    ensure_calls = []

    async def fake_ensure(**kwargs):
        ensure_calls.append(kwargs)
        return {
            "schema_id": "https://ns.adobe.com/x/schemas/provisioned",
            "schema_version": "1.0",
            "schema_title": "Xerabankaep Web Events Schema",
            "tenant_id": "tenant1",
            "dataset_id": "dataset-provisioned",
            "dataset_name": "Xerabankaep Web Event Dataset",
            "datatype_ids": {},
            "fieldgroup_id": "",
            "created": True,
            "source": "created_on_save",
        }

    monkeypatch.setattr(
        "core.platform.aep_websdk.cloud_setup.ensure_aep_web_event_schema_for_connect",
        fake_ensure,
    )

    class FakeLiveAEPClient:
        mode = "live"
        is_mock = False

        async def bind_datastream_dataset(self, datastream_id, dataset_id, schema_id=""):
            return {"bound": True, "datastream_id": datastream_id, "dataset_id": dataset_id}

    async def fake_resolve_aep_client(*args, **kwargs):
        return FakeLiveAEPClient()

    monkeypatch.setattr("core.platform.aep_websdk.aep_client.resolve_aep_client", fake_resolve_aep_client)

    request = SimpleNamespace(
        xdr_config={"aep_websdk_heal": "aep web sdk heal"},
        heal_context={
            "scenario_ids": ["aep_button_click_tracking"],
            "publish_environment": "development",
            "publish_environment_id": "EN123",
            # No schema/dataset — mirrors App Integrations ensure output.
            "aep_schema_id": "",
            "aep_schema_version": "",
            "aep_dataset_id": "",
            "datastream_id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
            "aep_sandbox_name": "xerago3",
        },
        report_suite_dev="",
        report_suite_staging="",
        report_suite_prod="",
        credentials=SimpleNamespace(api_key="k", client_secret="s", ims_org="org@AdobeOrg"),
        existing_property_id="PRtest123",
        healed_by_email="tester@example.com",
        healed_by_user_id=1,
    )

    await core.deploy.orchestrator.execute_implementation("impl-provision-1", request, config_id=7)

    assert len(ensure_calls) == 1
    assert ensure_calls[0]["project_title"] == "Xerabankaep"
    assert ensure_calls[0]["property_id"] == "PRtest123"

    stored = json.loads(fake_config.auto_tag_schema_details)
    assert stored["aep_schema_id"] == "https://ns.adobe.com/x/schemas/provisioned"
    assert stored["aep_dataset_id"] == "dataset-provisioned"
    assert stored["aep_tenant"] == "tenant1"
    assert fake_config.auto_tag_status == "completed"
    assert request.heal_context["aep_schema_id"] == "https://ns.adobe.com/x/schemas/provisioned"
    assert request.heal_context["aep_dataset_id"] == "dataset-provisioned"

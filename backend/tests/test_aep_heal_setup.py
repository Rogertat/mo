"""Mock-integration tests for the AEP Web SDK heal applier (services.aep_heal_setup).

Drives the full apply pipeline end-to-end against MockTagsClient — proving the reference
recipe (aep_button_click_tracking) produces an XDM data element + send-event rule, records
them on the manifest for rollback, and publishes. No Adobe calls.
"""
import pytest

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.setup import run_aep_heal_fix, run_aep_heal_rollback
from core.platform.aep_websdk.tags_client import MockTagsClient


async def test_run_aep_heal_fix_button_click_end_to_end():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])
    client = MockTagsClient(property_id="PRtest123")

    result = await run_aep_heal_fix(
        client, heal_plan=plan, manifest=manifest, property_id="PRtest123"
    )

    assert result["flow"] == "aep_websdk_heal"
    assert result["mock"] is True
    assert result["extension_id"].startswith("EX")
    assert len(result["applied"]) == 1

    applied = result["applied"][0]
    assert applied["scenario_id"] == "aep_button_click_tracking"
    assert applied["data_element_id"].startswith("DE")
    assert applied["rule_id"].startswith("RL")
    assert applied["event_component_id"].startswith("EC")  # B1: rule has a click trigger
    assert applied["xdm_path"] == "web.webInteraction.linkClicks.value"  # conformant {"value": 1} metric
    assert applied["trigger"] == "click"

    # Manifest records the created rule + data element with their scenario id (for rollback).
    assert len(manifest["created"]["rules"]) == 1
    # Two DEs: the shared click-name resolver + the recipe's XDM data element (2026-07-12:
    # %this.@cleanText% resolves empty on image-wrapped controls).
    des = manifest["created"]["data_elements"]
    assert {d["name"] for d in des} == {"AEP Heal - Click Name", "AEP Heal - Link Clicks XDM"}
    assert manifest["created"]["rules"][0]["scenario_id"] == "aep_button_click_tracking"
    xdm_de = [d for d in des if d["name"] == "AEP Heal - Link Clicks XDM"][0]
    assert xdm_de["scenario_id"] == "aep_button_click_tracking"

    # Published because there was a change.
    assert result["publish_status"] == "succeeded"
    assert result["library_id"].startswith("LB")


async def test_run_aep_heal_fix_binds_property_datastream_before_rules():
    from core.platform.aep_websdk.aep_client import MockAEPClient

    class FakeLiveAEPClient:
        mode = "live"
        is_mock = False

        async def bind_datastream_dataset(self, datastream_id, dataset_id, schema_id=""):
            return {"bound": True, "datastream_id": datastream_id, "dataset_id": dataset_id}

    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])
    client = MockTagsClient(property_id="PRtest123")
    datastream_id = "c015ad57-f769-4bbc-9583-073cc37a05a4"
    aep_client = FakeLiveAEPClient()
    events = []

    async def on_step(step_id, status, result=None):
        events.append((step_id, status))

    result = await run_aep_heal_fix(
        client,
        heal_plan=plan,
        manifest=manifest,
        property_id="PRtest123",
        datastream_id=datastream_id,
        dataset_id="dataset-abc",
        schema_id="https://ns.adobe.com/x/schemas/1",
        aep_client=aep_client,
        on_step=on_step,
    )

    assert events[:2] == [("datastream_bind", "running"), ("datastream_bind", "completed")]
    assert result["datastream_binding"]["bound"] is True
    assert result["dataset_id"] == "dataset-abc"


async def test_run_aep_heal_fix_blocks_mock_bind_on_real_datastream():
    from core.platform.aep_websdk.aep_client import MockAEPClient

    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    datastream_id = "c015ad57-f769-4bbc-9583-073cc37a05a4"

    with pytest.raises(ValueError, match="simulated"):
        await run_aep_heal_fix(
            client,
            heal_plan=plan,
            manifest=manifest,
            property_id="PRtest123",
            datastream_id=datastream_id,
            dataset_id="dataset-abc",
            schema_id="https://ns.adobe.com/x/schemas/1",
            aep_client=MockAEPClient(datastream_id=datastream_id),
        )


async def test_run_aep_heal_fix_references_data_element_by_name():
    # Launch's %…% token resolves data elements by NAME, not id (live sample: %XDM Variable% in
    # docs/aep-live-rule-samples/). The manifest keeps the DE id for rollback; the send-event
    # rule ref must carry the NAME or the deployed rule would send an empty XDM live.
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")

    captured = {}
    orig = client.create_websdk_rule

    async def spy(property_id, name, data_element_refs=None, trigger="click", element_selector="", condition_source=""):
        captured["refs"] = list(data_element_refs or [])
        return await orig(property_id, name, data_element_refs, trigger, element_selector, condition_source)

    client.create_websdk_rule = spy
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    expected_name = plan["fixes"][0]["data_element_name"]
    assert captured["refs"] == [expected_name]
    assert not captured["refs"][0].startswith("DE")  # a DE… id here = the old bug
    # Rollback still keyed by id:
    assert manifest["created"]["data_elements"][0]["id"].startswith("DE")


async def test_publish_attaches_created_resources_and_records_library():
    # A Reactor build ships only what the library CARRIES — the publish must attach the created
    # rule + data element ids and pin the exact environment; the library id lands on the
    # manifest so rollback can republish the same library.
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    result = await run_aep_heal_fix(
        client, heal_plan=plan, manifest=manifest, property_id="PRtest123",
        environment="development", environment_id="ENdev1",
        correlation_id="heal-1", tenant="_aeppsemea",
    )

    applied = result["applied"][0]
    assert captured["environment_id"] == "ENdev1"
    assert captured["resource_ids"]["rules"] == [applied["rule_id"]]
    # The library also carries the shared click-name resolver DE.
    attached_des = captured["resource_ids"]["data_elements"]
    assert applied["data_element_id"] in attached_des
    assert len(attached_des) == 2
    assert manifest["library_id"].startswith("LB")
    assert result["environment_id"] == "ENdev1"


async def test_publish_attaches_resolved_data_element_when_name_already_taken():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_page_view"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    de_name = plan["fixes"][0]["data_element_name"]
    existing_de_id = (await client.find_xdm_data_element("PRtest123", de_name))["data_element_id"]

    async def de_name_taken(*_args, **_kwargs):
        raise RuntimeError("has already been taken")

    client.create_xdm_data_element = de_name_taken

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    result = await run_aep_heal_fix(
        client, heal_plan=plan, manifest=manifest, property_id="PRtest123",
        environment="development", environment_id="ENdev1",
    )

    assert result["applied"][0]["data_element_id"] == existing_de_id
    assert captured["resource_ids"]["data_elements"] == [existing_de_id]
    assert captured["resource_ids"]["rules"] == [result["applied"][0]["rule_id"]]
    assert manifest["created"]["data_elements"] == []


async def test_rollback_republish_reuses_deploy_library_and_removes_resources():
    # Rollback republish = the deploy's library, minus exactly what the deploy added.
    # Phase 2 (2026-07-05): a fresh deploy records the relationship rows it created
    # (library_revision_rows), so the rollback strips surgically by ROW — the legacy
    # remove_resource_ids path is reserved for pre-Phase-2 manifests (covered in
    # test_aep_library_reuse.py::test_rollback_legacy_manifest_falls_back_to_resource_ids).
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    library_id = manifest["library_id"]
    recorded_rows = dict(manifest["library_revision_rows"])
    assert recorded_rows["rules"] and recorded_rows["data_elements"]

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    await run_aep_heal_rollback(
        client, manifest=manifest, property_id="PRtest123", environment_id="ENdev1"
    )

    assert captured["library_id"] == library_id
    assert captured["environment_id"] == "ENdev1"
    assert captured["remove_revision_rows"] == recorded_rows
    assert captured.get("remove_resource_ids") is None


async def test_rollback_deletes_resources_even_when_republish_fails():
    # 2026-07-05 fix: if the republish step throws (e.g. the env is still clogged, or a partial
    # deploy never built a library to strip), the rollback must STILL delete the created
    # resources — skipping the delete left orphans on the property (observed in a live run).
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    deploy = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    rule_id = deploy["applied"][0]["rule_id"]
    de_id = deploy["applied"][0]["data_element_id"]

    async def boom_publish(*_a, **_k):
        raise RuntimeError("environment-in-use")

    client.build_and_publish = boom_publish
    result = await run_aep_heal_rollback(
        client, manifest=manifest, property_id="PRtest123", environment_id="ENdev1"
    )

    # Republish failure is recorded, but the resources were still deleted.
    assert any("republish" in e for e in result["errors"])
    assert rule_id in (result["deleted"]["rules"] or [])
    assert de_id in (result["deleted"]["data_elements"] or [])
    assert result["rolled_back"] is True


async def test_run_aep_heal_fix_deterministic_ids():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    m1 = new_adobe_deploy_manifest()
    m2 = new_adobe_deploy_manifest()
    r1 = await run_aep_heal_fix(MockTagsClient(property_id="PRx"), heal_plan=plan, manifest=m1, property_id="PRx")
    r2 = await run_aep_heal_fix(MockTagsClient(property_id="PRx"), heal_plan=plan, manifest=m2, property_id="PRx")
    assert r1["applied"][0]["rule_id"] == r2["applied"][0]["rule_id"]
    assert r1["applied"][0]["data_element_id"] == r2["applied"][0]["data_element_id"]


async def test_run_aep_heal_fix_no_healable_scenarios_skips_publish():
    # A scenario with no recipe -> no fixes -> nothing created, no publish.
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_tracking_stability"]})
    manifest = new_adobe_deploy_manifest()
    result = await run_aep_heal_fix(
        MockTagsClient(property_id="PRx"), heal_plan=plan, manifest=manifest, property_id="PRx"
    )
    assert result["applied"] == []
    assert result["publish_status"] is None
    assert manifest["created"]["rules"] == []
    assert "aep_tracking_stability" in result["skipped_scenarios"]


async def test_run_aep_heal_rollback_deletes_and_republishes():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])
    client = MockTagsClient(property_id="PRtest123")

    apply_result = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    rule_id = apply_result["applied"][0]["rule_id"]
    de_id = apply_result["applied"][0]["data_element_id"]

    rollback = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")
    assert rollback["flow"] == "aep_websdk_heal_rollback"
    assert rollback["rolled_back"] is True
    assert rule_id in rollback["deleted"]["rules"]
    assert de_id in rollback["deleted"]["data_elements"]
    assert rollback["errors"] == []
    assert rollback["publish_status"] == "succeeded"  # republished after delete
    assert manifest["rolled_back"] is True


async def test_run_aep_heal_rollback_nothing_to_delete_skips_publish():
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRx")
    rollback = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRx")
    assert rollback["deleted"]["rules"] == []
    assert rollback["deleted"]["data_elements"] == []
    assert rollback["publish_status"] is None
    assert rollback["rolled_back"] is True


async def test_run_aep_heal_fix_multiple_recipes():
    plan = build_aep_heal_plan(
        {}, {"scenario_ids": ["aep_button_click_tracking", "aep_page_view"]}
    )
    manifest = new_adobe_deploy_manifest()
    result = await run_aep_heal_fix(
        MockTagsClient(property_id="PR1"), heal_plan=plan, manifest=manifest, property_id="PR1"
    )
    assert len(result["applied"]) == 2
    assert len(manifest["created"]["rules"]) == 2
    # 2 recipe DEs + the shared click-name resolver (button is a click recipe).
    assert len(manifest["created"]["data_elements"]) == 3
    assert {a["trigger"] for a in result["applied"]} == {"click", "pageload"}


async def test_run_aep_heal_fix_tier2_records_updated_not_created():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    manifest = new_adobe_deploy_manifest()
    result = await run_aep_heal_fix(
        MockTagsClient(property_id="PR1"), heal_plan=plan, manifest=manifest, property_id="PR1"
    )
    assert len(result["applied"]) == 1
    assert result["applied"][0]["fix_type"] == "correct_firing"
    assert result["applied"][0]["correction"] == "dedupe"
    assert len(manifest["updated"]["rules"]) == 1   # recorded as UPDATED, not created
    assert manifest["created"]["rules"] == []        # no new rule created
    assert manifest["updated"]["rules"][0].get("prior_state", {}).get("components")
    assert result["publish_status"] == "succeeded"


async def test_rollback_disables_before_republish():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    call_order: list[str] = []
    orig_disable = client.disable_resources_for_rollback
    orig_publish = client.build_and_publish

    async def spy_disable(property_id, resource_ids):
        call_order.append("disable")
        return await orig_disable(property_id, resource_ids)

    async def spy_publish(property_id, environment="staging", **kw):
        call_order.append("library_build")
        return await orig_publish(property_id, environment, **kw)

    client.disable_resources_for_rollback = spy_disable
    client.build_and_publish = spy_publish
    await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")

    assert call_order.index("disable") < call_order.index("library_build")


async def test_rollback_resolves_empty_data_element_id_for_strip():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_page_view"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    deploy = await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    de_name = plan["fixes"][0]["data_element_name"]
    existing_de_id = (await client.find_xdm_data_element("PRtest123", de_name))["data_element_id"]

    # Simulate adopted DE: manifest entry without id (as when name was already taken).
    manifest["created"]["data_elements"] = [{"name": de_name, "scenario_id": "aep_page_view"}]
    manifest["created"]["rules"] = [
        {
            "id": deploy["applied"][0]["rule_id"],
            "name": plan["fixes"][0]["rule_name"],
            "scenario_id": "aep_page_view",
        }
    ]

    captured_disable: dict = {}
    orig_disable = client.disable_resources_for_rollback

    async def spy_disable(property_id, resource_ids):
        captured_disable.update(resource_ids or {})
        return await orig_disable(property_id, resource_ids)

    client.disable_resources_for_rollback = spy_disable
    result = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")

    assert existing_de_id in (result["deleted"]["data_elements"] or [])
    assert existing_de_id in (captured_disable.get("data_elements") or [])
    assert manifest["created"]["data_elements"][0]["id"] == existing_de_id


async def test_run_aep_heal_rollback_restores_tier2_corrections():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_excessive_firing"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PR1")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PR1")
    corrected_id = manifest["updated"]["rules"][0]["id"]
    assert manifest["updated"]["rules"][0].get("prior_state")
    rollback = await run_aep_heal_rollback(client, manifest=manifest, property_id="PR1")
    assert rollback["rolled_back"] is True
    assert corrected_id in rollback["restored"]
    assert rollback["publish_status"] == "succeeded"
    assert manifest["updated"]["rules"][0].get("rolled_back") is True


async def test_tier2_rollback_restores_before_library_republish():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_duplicate_events"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PR1")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PR1")

    call_order: list[str] = []
    orig_restore = client.restore_firing_rule
    orig_publish = client.build_and_publish

    async def spy_restore(property_id, rule_id, *, prior_state=None):
        call_order.append("restore")
        return await orig_restore(property_id, rule_id, prior_state=prior_state)

    async def spy_publish(property_id, environment="staging", **kw):
        call_order.append("library_build")
        return await orig_publish(property_id, environment, **kw)

    client.restore_firing_rule = spy_restore
    client.build_and_publish = spy_publish
    await run_aep_heal_rollback(client, manifest=manifest, property_id="PR1")

    assert call_order.index("restore") < call_order.index("library_build")
    assert call_order.count("library_build") == 1

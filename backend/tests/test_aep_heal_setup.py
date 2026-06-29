"""Mock-integration tests for the AEP Web SDK heal applier (services.aep_heal_setup).

Drives the full apply pipeline end-to-end against MockTagsClient — proving the reference
recipe (aep_button_click_tracking) produces an XDM data element + send-event rule, records
them on the manifest for rollback, and publishes. No Adobe calls.
"""
from services.adobe_deploy_manifest import new_adobe_deploy_manifest
from services.aep_heal_plan import build_aep_heal_plan
from services.aep_heal_setup import run_aep_heal_fix, run_aep_heal_rollback
from services.tags_client import MockTagsClient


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
    assert applied["xdm_path"] == "web.webInteraction.linkClicks"
    assert applied["trigger"] == "click"

    # Manifest records the created rule + data element with their scenario id (for rollback).
    assert len(manifest["created"]["rules"]) == 1
    assert len(manifest["created"]["data_elements"]) == 1
    assert manifest["created"]["rules"][0]["scenario_id"] == "aep_button_click_tracking"
    assert manifest["created"]["data_elements"][0]["scenario_id"] == "aep_button_click_tracking"

    # Published because there was a change.
    assert result["publish_status"] == "succeeded"
    assert result["library_id"].startswith("LB")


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
    assert len(manifest["created"]["data_elements"]) == 2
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
    assert result["publish_status"] == "succeeded"


async def test_run_aep_heal_rollback_restores_tier2_corrections():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_excessive_firing"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PR1")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PR1")
    corrected_id = manifest["updated"]["rules"][0]["id"]
    rollback = await run_aep_heal_rollback(client, manifest=manifest, property_id="PR1")
    assert rollback["rolled_back"] is True
    assert corrected_id in rollback["restored"]
    assert rollback["publish_status"] == "succeeded"

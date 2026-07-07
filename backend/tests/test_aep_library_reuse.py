"""Phase 2 (2026-07-05): library REUSE — the heal joins the environment's existing library.

Covers, against a mocked Reactor transport:
1. Occupied environment → the deploy JOINS the occupant (no library create, no env assign,
   occupant never deleted) and reports ownership "existing".
2. Deps already attached on the joined library (by origin) are skipped — the occupant's
   own alloy/core rows are never duplicated or claimed as ours.
3. The publish records exactly the relationship rows it created (pre/post diff).
4. Surgical rollback (remove_revision_rows) deletes ONLY our rows; the occupant's rows
   survive. Legacy manifests (no recorded rows) keep the old strip-everything path.
5. run_aep_heal_fix / run_aep_heal_rollback thread ownership + rows through the manifest.

Helper parse functions are unit-tested at the bottom.
"""
import asyncio
import json

import pytest

from services.adobe_deploy_manifest import new_adobe_deploy_manifest
from services.aep_heal_plan import build_aep_heal_plan
from services.aep_heal_setup import run_aep_heal_fix, run_aep_heal_rollback
from services.tags_client import MockTagsClient
from services.websdk_publish import (
    extract_environment_library,
    extract_relationship_row_ids,
    extract_revision_origin_id,
)


def _service():
    from autotag_main import AutotagService

    return AutotagService()


_EXTENSIONS = {"data": [
    {"id": "EXalloy1", "attributes": {"name": "adobe-alloy"}},
    {"id": "EXcore1", "attributes": {"name": "core"}},
]}

# Occupant library on the environment, already carrying alloy+core revision rows.
_OCCUPANT = {"data": {"id": "LBcustomer", "attributes": {"name": "Customer Site Library"}}}
_OCCUPANT_EXT_ROWS = {"data": [
    {"id": "REVextA", "type": "extensions"},
    {"id": "REVextC", "type": "extensions"},
]}
_REV_ORIGINS = {
    "REVextA": {"data": {"relationships": {"origin": {"data": {"id": "EXalloy1"}}}}},
    "REVextC": {"data": {"relationships": {"origin": {"data": {"id": "EXcore1"}}}}},
}


def _join_handler_factory(captured):
    import httpx

    # Occupant library state mutated by attaches so pre/post diffs are realistic.
    lib_rows = {
        "rules": [{"id": "REVruleCUST", "type": "rules"}],
        "data_elements": [],
        "extensions": list(_OCCUPANT_EXT_ROWS["data"]),
    }

    def handler(request):
        url, method = str(request.url), request.method
        if url.endswith("/library") and "/environments/" in url:
            return httpx.Response(200, json=_OCCUPANT)
        for rtype in ("rules", "data_elements", "extensions"):
            if f"relationships/{rtype}" in url:
                if method == "GET":
                    return httpx.Response(200, json={"data": list(lib_rows[rtype])})
                if method == "POST":
                    body = json.loads(request.content.decode() or "{}")
                    captured.setdefault(f"attach_{rtype}", []).extend(body["data"])
                    for row in body["data"]:
                        lib_rows[rtype].append({"id": f"REVnew_{row['id']}", "type": rtype})
                    return httpx.Response(200, json={"data": list(lib_rows[rtype])})
                if method == "DELETE":
                    body = json.loads(request.content.decode() or "{}")
                    captured.setdefault(f"remove_{rtype}", []).extend(body["data"])
                    removed = {r["id"] for r in body["data"]}
                    lib_rows[rtype] = [r for r in lib_rows[rtype] if r["id"] not in removed]
                    return httpx.Response(200, json={})
        if "/extensions/REVext" in url:
            rev_id = url.rsplit("/", 1)[-1]
            return httpx.Response(200, json=_REV_ORIGINS[rev_id])
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds" in url:
            return httpx.Response(201, json={"data": {"id": "BLDj", "attributes": {"status": "succeeded"}}})
        if "/libraries" in url and method == "POST":
            captured["library_created"] = True
            return httpx.Response(201, json={"data": {"id": "LBnew"}})
        if "relationships/environment" in url:
            captured["env_assigned"] = True
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"unmatched": url})

    return handler, lib_rows


def test_deploy_joins_occupied_environment(adobe_http_mock, aep_credentials):
    captured = {}
    handler, lib_rows = _join_handler_factory(captured)
    adobe_http_mock(handler)

    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
        library_name="AEP Auto-Heal heal-x",
    ))

    # Joined, not created: occupant id kept, no create, no env assign, occupant name kept.
    assert res["library_id"] == "LBcustomer"
    assert res["library_ownership"] == "existing"
    assert "library_created" not in captured
    assert "env_assigned" not in captured
    assert res["name"] == "Customer Site Library"

    # Deps already on the occupant (origins EXalloy1/EXcore1) were skipped entirely.
    assert "attach_extensions" not in captured
    assert res["attached_extension_ids"] == []

    # Exactly OUR new rows were recorded (pre/post diff) — not the customer's REVruleCUST.
    assert res["attached_revision_rows"]["rules"] == ["REVnew_RL1"]
    assert res["attached_revision_rows"]["data_elements"] == ["REVnew_DE1"]
    assert "extensions" not in res["attached_revision_rows"]


def test_free_environment_still_creates_a_library(adobe_http_mock, aep_credentials):
    import httpx

    captured = {}

    def handler(request):
        url, method = str(request.url), request.method
        if url.endswith("/library") and "/environments/" in url:
            return httpx.Response(404, json={})  # env slot free
        if "relationships/environment" in url:
            captured["env_assigned"] = True
            return httpx.Response(200, json={})
        for rtype in ("rules", "data_elements", "extensions"):
            if f"relationships/{rtype}" in url and method == "POST":
                body = json.loads(request.content.decode() or "{}")
                rows = [{"id": f"REVnew_{r['id']}", "type": rtype} for r in body["data"]]
                return httpx.Response(200, json={"data": rows})
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds" in url:
            return httpx.Response(201, json={"data": {"id": "BLDc", "attributes": {"status": "succeeded"}}})
        if "/libraries" in url and method == "POST":
            captured["library_created"] = True
            return httpx.Response(201, json={"data": {"id": "LBnew"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        resource_ids={"rules": ["RL1"]},
        library_name="AEP Auto-Heal heal-y",
    ))
    assert captured.get("library_created") is True
    assert captured.get("env_assigned") is True
    assert res["library_id"] == "LBnew"
    assert res["library_ownership"] == "created"
    # Deps attach on a fresh library, and their new rows are recorded as ours.
    assert set(res["attached_extension_ids"]) == {"EXalloy1", "EXcore1"}
    assert res["attached_revision_rows"]["rules"] == ["REVnew_RL1"]


def test_surgical_rollback_removes_only_our_rows(adobe_http_mock, aep_credentials):
    captured = {}
    handler, lib_rows = _join_handler_factory(captured)
    adobe_http_mock(handler)
    lib_rows["rules"].append({"id": "REVnew_RL1", "type": "rules"})
    lib_rows["data_elements"].append({"id": "REVnew_DE1", "type": "data_elements"})

    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        library_id="LBcustomer",
        remove_revision_rows={"rules": ["REVnew_RL1"], "data_elements": ["REVnew_DE1"]},
    ))
    assert res["status"] == "succeeded"
    assert captured["remove_rules"] == [{"id": "REVnew_RL1", "type": "rules"}]
    assert captured["remove_data_elements"] == [{"id": "REVnew_DE1", "type": "data_elements"}]
    # The customer's rule row and extension rows were never touched.
    assert {r["id"] for r in lib_rows["rules"]} == {"REVruleCUST"}
    assert {r["id"] for r in lib_rows["extensions"]} == {"REVextA", "REVextC"}


def test_legacy_manifest_still_strips_everything(adobe_http_mock, aep_credentials):
    captured = {}
    handler, lib_rows = _join_handler_factory(captured)
    adobe_http_mock(handler)

    asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        library_id="LBcustomer",
        remove_resource_ids={"rules": ["RL1"]},
    ))
    # Legacy path: EVERY row of EVERY type stripped (pre-Phase-2 own-library semantics).
    assert lib_rows["rules"] == [] and lib_rows["extensions"] == []


# --------------------------------------------------------------------------- #
# Heal-setup pipeline (mock client): ownership + rows ride the manifest
# --------------------------------------------------------------------------- #
async def test_heal_fix_records_ownership_and_revision_rows_on_manifest():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest(scenario_ids=["aep_button_click_tracking"])
    client = MockTagsClient(property_id="PRtest123")

    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")

    assert manifest["library_ownership"] == "created"  # mock has no occupant
    rows = manifest["library_revision_rows"]
    assert rows["rules"] and rows["rules"][0].startswith("RV")
    assert rows["data_elements"] and rows["data_elements"][0].startswith("RV")


async def test_rollback_uses_surgical_rows_when_recorded():
    plan = build_aep_heal_plan({}, {"scenario_ids": ["aep_button_click_tracking"]})
    manifest = new_adobe_deploy_manifest()
    client = MockTagsClient(property_id="PRtest123")
    await run_aep_heal_fix(client, heal_plan=plan, manifest=manifest, property_id="PRtest123")
    recorded_rows = dict(manifest["library_revision_rows"])

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kwargs):
        captured.update(kwargs)
        return await orig(property_id, environment, **kwargs)

    client.build_and_publish = spy
    result = await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")

    assert result["rolled_back"] is True
    assert captured["remove_revision_rows"] == recorded_rows
    assert captured.get("remove_resource_ids") is None  # surgical path, not legacy


async def test_rollback_legacy_manifest_falls_back_to_resource_ids():
    manifest = new_adobe_deploy_manifest()
    from services.adobe_deploy_manifest import record_created

    record_created(manifest, "rules", "RL1", "Old Rule", scenario_id="s1")
    record_created(manifest, "data_elements", "DE1", "Old DE", scenario_id="s1")
    manifest["library_id"] = "LBold"
    manifest["library_extension_ids"] = ["EXalloy1"]
    # No library_revision_rows — a pre-Phase-2 manifest.

    client = MockTagsClient(property_id="PRtest123")
    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kwargs):
        captured.update(kwargs)
        return await orig(property_id, environment, **kwargs)

    client.build_and_publish = spy
    await run_aep_heal_rollback(client, manifest=manifest, property_id="PRtest123")

    assert captured.get("remove_revision_rows") is None
    assert captured["remove_resource_ids"] == {
        "rules": ["RL1"], "data_elements": ["DE1"], "extensions": ["EXalloy1"],
    }


# --------------------------------------------------------------------------- #
# Parse helpers
# --------------------------------------------------------------------------- #
def test_extract_environment_library():
    assert extract_environment_library(_OCCUPANT) == ("LBcustomer", "Customer Site Library")
    assert extract_environment_library({"data": None}) == ("", "")
    assert extract_environment_library({"data": []}) == ("", "")  # list shape = no occupant
    assert extract_environment_library({}) == ("", "")


def test_extract_relationship_row_ids():
    assert extract_relationship_row_ids(_OCCUPANT_EXT_ROWS) == ["REVextA", "REVextC"]
    assert extract_relationship_row_ids({"data": {}}) == []
    assert extract_relationship_row_ids({}) == []


def test_extract_revision_origin_id():
    assert extract_revision_origin_id(_REV_ORIGINS["REVextA"]) == "EXalloy1"
    assert extract_revision_origin_id({"data": {"relationships": {}}}) == ""
    assert extract_revision_origin_id({}) == ""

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

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.setup import run_aep_heal_fix, run_aep_heal_rollback
from core.platform.aep_websdk.tags_client import MockTagsClient
from core.platform.aep_websdk.publish import (
    extract_environment_library,
    extract_relationship_row_ids,
    extract_revision_origin_id,
)


def _service():
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


def _patch_websdk_co_publish(service, *, extension_schedule=None):
    async def fake_revise(_token, _creds, resource_type, resource_id):
        return f"REVco_{resource_id}"

    async def fake_schedule(_token, _creds, head_id, **kwargs):
        if extension_schedule is not None:
            return extension_schedule(head_id, kwargs)
        return ""

    async def fake_collect_ext_refs(
        _token,
        _creds,
        *,
        rule_ids,
        data_element_ids,
        extension_candidate_ids,
        co_publish,
    ):
        refs = {str(ext_id).strip() for ext_id in (extension_candidate_ids or []) if str(ext_id or "").strip()}
        refs.update(
            await service.collect_launch_resource_extension_dependency_ids(
                _token, _creds, list(rule_ids or []), list(data_element_ids or [])
            )
        )
        return refs

    async def fake_schedule_ext_refs(_token, _creds, extension_refs, **kwargs):
        scheduled: set[str] = set()
        for extension_ref in extension_refs or []:
            revision_id = await fake_schedule(_token, _creds, extension_ref, **kwargs)
            if revision_id:
                scheduled.add(revision_id)
        return scheduled

    service.revise_launch_resource_for_co_publish = fake_revise  # type: ignore[method-assign]
    service.schedule_launch_extension_revision_for_library = fake_schedule  # type: ignore[method-assign]
    service._collect_extension_refs_for_library_publish = fake_collect_ext_refs  # type: ignore[method-assign]
    service._schedule_extension_refs_for_library_publish = fake_schedule_ext_refs  # type: ignore[method-assign]
    return service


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
_EXTENSION_HEADS = {
    "EXalloy1": {
        "data": {
            "id": "EXalloy1",
            "type": "extensions",
            "attributes": {"name": "adobe-alloy", "dirty": False, "revision_number": 1},
            "relationships": {"origin": {"data": {"id": "EXalloy1", "type": "extensions"}}},
        }
    },
    "EXcore1": {
        "data": {
            "id": "EXcore1",
            "type": "extensions",
            "attributes": {"name": "core", "dirty": False, "revision_number": 1},
            "relationships": {"origin": {"data": {"id": "EXcore1", "type": "extensions"}}},
        }
    },
}
_EXTENSION_REVISIONS = {
    "REVextA": {
        "data": {
            "id": "REVextA",
            "type": "extensions",
            "attributes": {"name": "adobe-alloy", "dirty": False, "revision_number": 1},
            "relationships": {"origin": {"data": {"id": "EXalloy1", "type": "extensions"}}},
        }
    },
    "REVextA_upgraded": {
        "data": {
            "id": "REVextA_upgraded",
            "type": "extensions",
            "attributes": {"name": "adobe-alloy", "dirty": False, "revision_number": 2},
            "relationships": {"origin": {"data": {"id": "EXalloy1", "type": "extensions"}}},
        }
    },
    "REVextC": {
        "data": {
            "id": "REVextC",
            "type": "extensions",
            "attributes": {"name": "core", "dirty": False, "revision_number": 1},
            "relationships": {"origin": {"data": {"id": "EXcore1", "type": "extensions"}}},
        }
    },
}
_HEAL_RESOURCES = {
    "RL1": {
        "data": {
            "id": "RL1",
            "type": "rules",
            "relationships": {"extension": {"data": {"id": "EXalloy1", "type": "extensions"}}},
        }
    },
    "DE1": {
        "data": {
            "id": "DE1",
            "type": "data_elements",
            "relationships": {"extension": {"data": {"id": "EXalloy1", "type": "extensions"}}},
        }
    },
}


def _join_handler_factory(captured, lib_state=None, *, alloy_latest_revision="REVextA"):
    import httpx

    if lib_state is None:
        lib_state = {"state": "development"}

    revision_lists = {
        "EXalloy1": {"data": [_EXTENSION_REVISIONS[alloy_latest_revision]["data"]]},
        "EXcore1": {"data": [_EXTENSION_REVISIONS["REVextC"]["data"]]},
    }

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
        if "/libraries/" in url and method == "GET" and "/relationships/" not in url and "/builds" not in url:
            lib_id = url.split("/libraries/", 1)[1].split("/")[0]
            return httpx.Response(200, json={
                "data": {
                    "id": lib_id,
                    "attributes": {
                        "state": lib_state["state"],
                        "name": "Customer Site Library",
                    },
                },
            })
        if "/libraries/" in url and method == "PATCH" and "/relationships/" not in url:
            body = json.loads(request.content.decode() or "{}")
            action = ((body.get("data") or {}).get("meta") or {}).get("action")
            if action == "reject":
                lib_state["state"] = "rejected"
            elif action == "develop":
                lib_state["state"] = "development"
            captured.setdefault("transitions", []).append(action)
            return httpx.Response(200, json={
                "data": {"id": "LBcustomer", "attributes": {"state": lib_state["state"]}},
            })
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
        if "/rule_components" in url:
            return httpx.Response(200, json={"data": []})
        for resource_id, payload in _HEAL_RESOURCES.items():
            if f"/{payload['data']['type']}/{resource_id}" in url and method == "GET":
                return httpx.Response(200, json=payload)
        if "/extensions/" in url and "/revisions" in url and method == "GET":
            head_id = url.split("/extensions/", 1)[1].split("/")[0]
            return httpx.Response(200, json=revision_lists.get(head_id, {"data": []}))
        for ext_id, payload in {**_EXTENSION_HEADS, **_EXTENSION_REVISIONS}.items():
            if url.endswith(f"/extensions/{ext_id}") and method == "GET":
                return httpx.Response(200, json=payload)
        if "/properties/" in url and "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds/BLDj" in url and method == "GET":
            return httpx.Response(200, json={"data": {"id": "BLDj", "attributes": {"status": "succeeded"}}})
        if url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLDj", "attributes": {"status": "pending"}}})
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
    service = _patch_websdk_co_publish(_service())

    res = asyncio.run(service.build_and_publish_websdk(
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
    assert res["attached_revision_rows"]["rules"] == ["REVnew_REVco_RL1"]
    assert res["attached_revision_rows"]["data_elements"] == ["REVnew_REVco_DE1"]
    assert "extensions" not in res["attached_revision_rows"]


def test_deploy_attaches_upgraded_extension_on_joined_library(adobe_http_mock, aep_credentials):
    captured = {}
    handler, _lib_rows = _join_handler_factory(
        captured, alloy_latest_revision="REVextA_upgraded"
    )
    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(
        _service(),
        extension_schedule=lambda head_id, _kwargs: (
            "REVextA_upgraded" if head_id == "EXalloy1" else ""
        ),
    )

    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
        library_name="AEP Auto-Heal heal-x",
    ))

    assert res["status"] == "succeeded"
    assert "EXalloy1" in res["attached_extension_ids"]
    assert "EXcore1" not in res["attached_extension_ids"]
    assert captured.get("remove_extensions") == [{"id": "REVextA", "type": "extensions"}]
    assert "REVnew_REVextA_upgraded" in res["attached_revision_rows"]["extensions"]


def test_deploy_unwinds_submitted_occupant_before_build(adobe_http_mock, aep_credentials):
    captured = {}
    lib_state = {"state": "submitted"}
    handler, _lib_rows = _join_handler_factory(captured, lib_state=lib_state)
    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(_service())

    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        resource_ids={"rules": ["RL1"]},
        library_name="AEP Auto-Heal heal-x",
    ))

    assert res["status"] == "succeeded"
    assert captured["transitions"] == ["reject", "develop"]
    assert lib_state["state"] == "development"


def test_free_environment_still_creates_a_library(adobe_http_mock, aep_credentials):
    import httpx

    from tests.reactor_mock_helpers import mock_reactor_library_get_response

    captured = {}

    def handler(request):
        url, method = str(request.url), request.method
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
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
        if "/rules/RL1" in url and method == "GET":
            return httpx.Response(200, json={
                "data": {
                    "id": "RL1",
                    "type": "rules",
                    "relationships": {"extension": {"data": {"id": "EXalloy1", "type": "extensions"}}},
                }
            })
        if "/rule_components" in url:
            return httpx.Response(200, json={"data": []})
        if "/builds/BLDc" in url and method == "GET":
            return httpx.Response(200, json={"data": {"id": "BLDc", "attributes": {"status": "succeeded"}}})
        if url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLDc", "attributes": {"status": "pending"}}})
        if "/libraries" in url and method == "POST":
            captured["library_created"] = True
            return httpx.Response(201, json={"data": {"id": "LBnew"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(_service())
    res = asyncio.run(service.build_and_publish_websdk(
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
    assert res["attached_revision_rows"]["rules"] == ["REVnew_REVco_RL1"]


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
    # The customer's rule row survives; rollback republish re-attaches upgraded extensions.
    assert {r["id"] for r in lib_rows["rules"]} == {"REVruleCUST"}
    assert "attach_extensions" in captured


def test_surgical_rollback_reattaches_upgraded_extensions_before_build(adobe_http_mock, aep_credentials):
    captured = {}
    handler, lib_rows = _join_handler_factory(
        captured, alloy_latest_revision="REVextA_upgraded"
    )
    adobe_http_mock(handler)
    lib_rows["rules"].append({"id": "REVnew_RL1", "type": "rules"})
    lib_rows["data_elements"].append({"id": "REVnew_DE1", "type": "data_elements"})

    service = _patch_websdk_co_publish(
        _service(),
        extension_schedule=lambda head_id, _kwargs: (
            "REVextA_upgraded" if head_id == "EXalloy1" else ""
        ),
    )
    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        library_id="LBcustomer",
        remove_revision_rows={"rules": ["REVnew_RL1"], "data_elements": ["REVnew_DE1"]},
    ))
    assert res["status"] == "succeeded"
    assert "attach_extensions" in captured
    assert any(
        "REVextA_upgraded" in str(row.get("id"))
        for row in captured.get("attach_extensions") or []
    )


def test_legacy_manifest_still_strips_everything(adobe_http_mock, aep_credentials):
    captured = {}
    handler, lib_rows = _join_handler_factory(captured)
    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(
        _service(),
        extension_schedule=lambda head_id, _kwargs: (
            "REVextA_upgraded" if head_id == "EXalloy1" else ""
        ),
    )

    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        library_id="LBcustomer",
        remove_resource_ids={"rules": ["RL1"]},
    ))
    # Legacy path: EVERY row of EVERY type stripped (pre-Phase-2 own-library semantics),
    # then upgraded alloy/core extensions are re-attached so the build can succeed.
    assert res["status"] == "succeeded"
    assert lib_rows["rules"] == []
    assert "attach_extensions" in captured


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
    from core.platform.launch.manifest import record_created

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
    assert captured["remove_resource_ids"]["rules"] == ["RL1"]
    assert captured["remove_resource_ids"]["data_elements"] == ["DE1"]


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
    assert extract_revision_origin_id(_EXTENSION_REVISIONS["REVextA"]) == "EXalloy1"
    assert extract_revision_origin_id({"data": {"relationships": {}}}) == ""
    assert extract_revision_origin_id({}) == ""

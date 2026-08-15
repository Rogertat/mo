"""Tests for Web SDK library build + publish (WBS 2.3 — completed 2026-07-04).

Unit: pure payload/parse builders (environment pinning, resource attachment, terminal
states). Mock-integration: AutotagService.build_and_publish_websdk full flow — resolve
environment -> create library -> assign environment -> attach resources (+ alloy/core
dependencies) -> build -> poll to terminal — via a mocked Reactor transport. NO live
Reactor write is fired.
"""

import asyncio
import json

import pytest
from fastapi import HTTPException

from tests.reactor_mock_helpers import mock_reactor_library_get_response
from core.platform.aep_websdk.publish import (
    LIBRARY_PUBLISH_SUBSTEPS,
    build_library_environment_relationship_payload,
    build_library_payload,
    build_library_typed_resources_payload,
    build_status_from_response,
    extract_build_id,
    extract_library_id,
    is_build_terminal,
    make_library_publish_progress,
    resolve_environment_id,
)


# --------------------------------------------------------------------------- #
# Library publish progress sub-steps (walker)
# --------------------------------------------------------------------------- #
def _make_recording_walker():
    events = []

    async def report(step_id, status, result=None):
        events.append((step_id, status))

    advance_to, on_phase = make_library_publish_progress(report)
    return events, advance_to, on_phase


def test_publish_progress_walker_full_phase_sequence():
    events, _advance, on_phase = _make_recording_walker()

    async def run():
        for phase in ("prepare_library", "revisions", "attach", "build"):
            await on_phase(phase)

    asyncio.run(run())
    assert events == [
        ("library_prepare", "running"),
        ("library_prepare", "completed"),
        ("library_revisions", "running"),
        ("library_revisions", "completed"),
        ("library_attach", "running"),
        ("library_attach", "completed"),
        ("library_build", "running"),
    ]


def test_publish_progress_walker_walks_skipped_substeps_to_the_end():
    # A tags client that never emits phases: advance_to("library_build") after the
    # publish must still take every sub-step through running -> completed (the UI's
    # deploy-complete check requires no pending steps).
    events, advance_to, _on_phase = _make_recording_walker()

    async def run():
        await advance_to("library_prepare")
        await advance_to("library_build")

    asyncio.run(run())
    running = [sid for sid, status in events if status == "running"]
    assert running == list(LIBRARY_PUBLISH_SUBSTEPS)
    completed = [sid for sid, status in events if status == "completed"]
    assert completed == list(LIBRARY_PUBLISH_SUBSTEPS[:-1])


def test_publish_progress_walker_ignores_unknown_and_repeated_phases():
    events, _advance, on_phase = _make_recording_walker()

    async def run():
        await on_phase("prepare_library")
        await on_phase("prepare_library")  # repeat: no duplicate events
        await on_phase("not-a-phase")      # unknown: ignored
        await on_phase("revisions")
        await on_phase("prepare_library")  # backwards: ignored

    asyncio.run(run())
    assert events == [
        ("library_prepare", "running"),
        ("library_prepare", "completed"),
        ("library_revisions", "running"),
    ]


# --------------------------------------------------------------------------- #
# Pure builders
# --------------------------------------------------------------------------- #
def test_library_payload():
    payload = build_library_payload("Web SDK Library (staging)")
    assert payload["data"]["type"] == "libraries"
    assert payload["data"]["attributes"]["name"] == "Web SDK Library (staging)"


def test_environment_relationship_payload():
    payload = build_library_environment_relationship_payload("ENdev1")
    assert payload == {"data": {"id": "ENdev1", "type": "environments"}}


def test_typed_resources_payload_revises_heads():
    # One call PER TYPE (live-verified: no combined relationships/resources endpoint exists);
    # each row HEAD-revised so the library carries a concrete revision.
    payload = build_library_typed_resources_payload("rules", ["RL1", "", "RL2"])
    assert payload == {"data": [
        {"id": "RL1", "type": "rules", "meta": {"action": "revise"}},
        {"id": "RL2", "type": "rules", "meta": {"action": "revise"}},
    ]}


def test_typed_resources_removal_payload_has_no_meta():
    payload = build_library_typed_resources_payload("data_elements", ["DE1"], revise=False)
    assert payload == {"data": [{"id": "DE1", "type": "data_elements"}]}


def test_resolve_environment_id_single_match():
    body = {"data": [
        {"id": "ENs", "attributes": {"stage": "staging"}},
        {"id": "ENd", "attributes": {"stage": "development"}},
    ]}
    assert resolve_environment_id(body, "development") == ("ENd", "")


def test_resolve_environment_id_refuses_to_guess_between_multiple():
    # The live test property has THREE dev environments — guessing would publish where
    # the site never looks. Ambiguity must be an explicit error.
    body = {"data": [
        {"id": "ENd1", "attributes": {"stage": "development", "library_name": "a.js"}},
        {"id": "ENd2", "attributes": {"stage": "development", "library_name": "b.js"}},
    ]}
    env_id, err = resolve_environment_id(body, "development")
    assert env_id == ""
    assert "2 'development' environments" in err
    assert "ENd1" in err and "ENd2" in err


def test_resolve_environment_id_none_and_bad_body():
    assert resolve_environment_id({"data": []}, "staging")[0] == ""
    assert resolve_environment_id("nope", "staging")[0] == ""


def test_parse_environment_in_use_library_id():
    from core.platform.aep_websdk.publish import (
        is_heal_library_name,
        parse_environment_in_use_library_id,
    )

    # Real Reactor 409 body shape (escaped quotes as they arrive over the wire).
    err = ('{"errors":[{"code":"environment-in-use","detail":"Environment \\"EN5df\\" is '
           'already in use by library \\"LB15a32bf2c96f46418536d184a4cf1cc1\\"."}]}')
    assert parse_environment_in_use_library_id(err) == "LB15a32bf2c96f46418536d184a4cf1cc1"
    # Unescaped variant + no-match.
    assert parse_environment_in_use_library_id('already in use by library "LBabc123"') == "LBabc123"
    assert parse_environment_in_use_library_id("some other error") == ""
    assert parse_environment_in_use_library_id("") == ""

    assert is_heal_library_name("AEP Auto-Heal heal-live-9c85") is True
    assert is_heal_library_name("AEP Auto-Heal Rollback") is True
    assert is_heal_library_name("true_measure library") is False
    assert is_heal_library_name("") is False


def test_is_build_terminal():
    assert is_build_terminal("succeeded")
    assert is_build_terminal("FAILED")
    assert not is_build_terminal("pending")
    assert not is_build_terminal("")


@pytest.mark.parametrize("extractor", [extract_library_id, extract_build_id])
def test_id_extractors(extractor):
    assert extractor({"data": {"id": "X1"}}) == "X1"
    assert extractor({"data": [{"id": "X2"}]}) == "X2"
    assert extractor({"id": "X3"}) == "X3"
    assert extractor({}) == ""


def test_build_status():
    assert build_status_from_response({"data": {"attributes": {"status": "succeeded"}}}) == "succeeded"
    assert build_status_from_response({"data": {"attributes": {}}}) == "pending"
    assert build_status_from_response({}) == "pending"
    assert build_status_from_response("x") == "pending"


# --------------------------------------------------------------------------- #
# Mock-integration (full live flow against a mocked transport)
# --------------------------------------------------------------------------- #
def _service():
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


def _patch_websdk_co_publish(service):
    async def fake_revise(_token, _creds, resource_type, resource_id):
        return f"REVco_{resource_id}"

    async def fake_schedule(_token, _creds, head_id, **kwargs):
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


# Route note: matching is by substring, first hit wins — most specific needles first.
_ENVIRONMENTS = {"data": [{"id": "ENdev1", "attributes": {"stage": "staging"}}]}
_EXTENSIONS = {"data": [
    {"id": "EXalloy1", "attributes": {"name": "adobe-alloy"}},
    {"id": "EXcore1", "attributes": {"name": "core"}},
    {"id": "EXother", "attributes": {"name": "iridium-demosystem"}},
]}


def test_build_and_publish_full_flow_attaches_env_and_resources(adobe_http_mock, aep_credentials):
    import httpx

    captured = {}

    def handler(request):
        url, method = str(request.url), request.method
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
        if "relationships/environment" in url:
            captured["env_rel"] = json.loads(request.content.decode() or "{}")
            return httpx.Response(200, json={})
        for rtype in ("rules", "data_elements", "extensions"):
            if f"relationships/{rtype}" in url:
                captured.setdefault(rtype, []).extend(json.loads(request.content.decode() or "{}")["data"])
                return httpx.Response(200, json={})
        if "/environments" in url:
            return httpx.Response(200, json=_ENVIRONMENTS)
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
        if "/data_elements/DE1" in url and method == "GET":
            return httpx.Response(200, json={
                "data": {
                    "id": "DE1",
                    "type": "data_elements",
                    "relationships": {"extension": {"data": {"id": "EXalloy1", "type": "extensions"}}},
                }
            })
        if "/rule_components" in url:
            return httpx.Response(200, json={"data": []})
        if "/builds/BLD9" in url and method == "GET":
            return httpx.Response(200, json={"data": {"id": "BLD9", "attributes": {"status": "succeeded"}}})
        if url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD9", "attributes": {"status": "pending"}}})
        if "/libraries" in url and method == "POST":
            captured["library"] = json.loads(request.content.decode() or "{}")
            return httpx.Response(201, json={"data": {"id": "LB9"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(_service())
    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "staging",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
    ))
    assert res["library_id"] == "LB9"
    assert res["build_id"] == "BLD9"
    assert res["status"] == "succeeded"
    assert res["environment_id"] == "ENdev1"  # resolved from the single staging env
    assert captured["env_rel"]["data"] == {"id": "ENdev1", "type": "environments"}
    # Co-publish allocates fresh revision snapshots — attach them directly (no revise meta).
    assert [r["id"] for r in captured["rules"]] == ["REVco_RL1"]
    assert [r["id"] for r in captured["data_elements"]] == ["REVco_DE1"]
    assert {r["id"] for r in captured["extensions"]} == {"EXalloy1", "EXcore1"}
    assert all("meta" not in r for r in captured["rules"] + captured["data_elements"])
    assert all(r["meta"] == {"action": "revise"} for r in captured["extensions"])


def test_build_and_publish_explicit_environment_id_skips_lookup(adobe_http_mock, aep_credentials):
    import httpx

    # No "/environments" route: an env-listing call would return 404 and fail the run.
    def handler(request):
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
        url = str(request.url)
        if "relationships/" in url:
            return httpx.Response(200, json={})
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/rules/RL1" in url and request.method == "GET":
            return httpx.Response(200, json={
                "data": {
                    "id": "RL1",
                    "type": "rules",
                    "relationships": {"extension": {"data": {"id": "EXalloy1", "type": "extensions"}}},
                }
            })
        if "/rule_components" in url:
            return httpx.Response(200, json={"data": []})
        if "/builds/BLD9" in url and request.method == "GET":
            return httpx.Response(200, json={"data": {"id": "BLD9", "attributes": {"status": "succeeded"}}})
        if url.endswith("/builds") and request.method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD9", "attributes": {"status": "pending"}}})
        if "/libraries" in url and request.method == "POST":
            return httpx.Response(201, json={"data": {"id": "LB9"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(_service())
    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        environment_id="ENpinned",
        resource_ids={"rules": ["RL1"]},
    ))
    assert res["environment_id"] == "ENpinned"
    assert res["status"] == "succeeded"


def test_build_and_publish_ambiguous_environment_raises_409(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "/environments": (200, {"data": [
            {"id": "ENd1", "attributes": {"stage": "development"}},
            {"id": "ENd2", "attributes": {"stage": "development"}},
        ]}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1", "development"))
    assert exc.value.status_code == 409
    assert "ENd1" in exc.value.detail


def test_build_and_publish_polls_pending_build_to_success(adobe_http_mock, aep_credentials):
    import httpx

    calls = {"status_gets": 0}

    def handler(request):
        url, method = str(request.url), request.method
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
        if "relationships/" in url:
            return httpx.Response(200, json={})
        if "/environments" in url:
            return httpx.Response(200, json=_ENVIRONMENTS)
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds/" not in url and url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD1", "attributes": {"status": "pending"}}})
        if "/builds/BLD1" in url and method == "GET":
            calls["status_gets"] += 1
            status = "pending" if calls["status_gets"] < 2 else "succeeded"
            return httpx.Response(200, json={"data": {"id": "BLD1", "attributes": {"status": status}}})
        if "/libraries" in url and method == "POST":
            return httpx.Response(201, json={"data": {"id": "LB1"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    service = _patch_websdk_co_publish(_service())
    res = asyncio.run(service.build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "staging", poll_interval_s=0.01,
    ))
    assert res["status"] == "succeeded"
    assert calls["status_gets"] >= 2  # actually polled past 'pending'


def test_build_and_publish_failed_build_raises_502(adobe_http_mock, aep_credentials):
    import httpx

    def handler(request):
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
        url, method = str(request.url), request.method
        if "relationships/environment" in url:
            return httpx.Response(200, json={})
        if "/environments" in url:
            return httpx.Response(200, json=_ENVIRONMENTS)
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds/BLD9" in url and method == "GET":
            return httpx.Response(200, json={
                "data": {
                    "id": "BLD9",
                    "attributes": {"status": "failed"},
                    "meta": {
                        "status_details": {
                            "errors": [{"detail": "Rule component references missing data element."}],
                        },
                    },
                },
            })
        if url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD9", "attributes": {"status": "pending"}}})
        if "/libraries" in url and method == "POST":
            return httpx.Response(201, json={"data": {"id": "LB9"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 502
    assert "Rule component references missing data element." in exc.value.detail


def test_build_and_publish_rollback_reuses_library_and_removes_resources(adobe_http_mock, aep_credentials):
    import httpx

    captured = {}

    # The library's relationship rows hold REVISION ids (not the original resource ids) — the
    # strip must read them and delete exactly those rows (live-verified).
    _REVISIONS = {"rules": "RLrev1", "data_elements": "DErev1", "extensions": "EXrev1"}

    def handler(request):
        url, method = str(request.url), request.method
        lib_resp = mock_reactor_library_get_response(request, name="Rollback Library")
        if lib_resp is not None:
            return lib_resp
        for rtype, rev_id in _REVISIONS.items():
            if f"relationships/{rtype}" in url:
                if method == "GET":
                    return httpx.Response(200, json={"data": [{"id": rev_id, "type": rtype}]})
                if method == "DELETE":
                    captured.setdefault("removed", []).extend(json.loads(request.content.decode() or "{}")["data"])
                    return httpx.Response(200, json={})
        if "/builds/BLD2" in url and method == "GET":
            return httpx.Response(200, json={"data": {"id": "BLD2", "attributes": {"status": "succeeded"}}})
        if url.endswith("/builds") and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD2", "attributes": {"status": "pending"}}})
        if "/libraries" in url and method == "POST":
            captured["library_created"] = True
            return httpx.Response(201, json={"data": {"id": "LBnew"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "development",
        library_id="LBdeploy",
        remove_resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
    ))
    assert res["library_id"] == "LBdeploy"  # reused, not recreated
    assert "library_created" not in captured
    # Stripped by REVISION ids read from the library — all three types, no meta on removal.
    assert {r["id"] for r in captured["removed"]} == {"RLrev1", "DErev1", "EXrev1"}
    assert all("meta" not in r for r in captured["removed"])
    assert res["status"] == "succeeded"


def test_build_and_publish_library_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "/environments": (200, _ENVIRONMENTS),
        "/libraries": (500, {"error": "boom"}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500


def test_build_and_publish_build_error_raises(adobe_http_mock, aep_credentials):
    import httpx

    def handler(request):
        lib_resp = mock_reactor_library_get_response(request)
        if lib_resp is not None:
            return lib_resp
        url = str(request.url)
        if "relationships/environment" in url:
            return httpx.Response(200, json={})
        if "/environments" in url:
            return httpx.Response(200, json=_ENVIRONMENTS)
        if "/extensions" in url:
            return httpx.Response(200, json=_EXTENSIONS)
        if "/builds" in url:
            return httpx.Response(500, json={"error": "boom"})
        if "/libraries" in url and request.method == "POST":
            return httpx.Response(201, json={"data": {"id": "LB9"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500
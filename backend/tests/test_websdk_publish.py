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

from services.websdk_publish import (
    build_library_environment_relationship_payload,
    build_library_payload,
    build_library_typed_resources_payload,
    build_status_from_response,
    extract_build_id,
    extract_library_id,
    is_build_terminal,
    resolve_environment_id,
)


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
    from services.websdk_publish import (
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
    from autotag_main import AutotagService

    return AutotagService()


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
        if "/builds" in url:
            return httpx.Response(201, json={"data": {"id": "BLD9", "attributes": {"status": "succeeded"}}})
        if "/libraries" in url and method == "POST":
            captured["library"] = json.loads(request.content.decode() or "{}")
            return httpx.Response(201, json={"data": {"id": "LB9"}})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "staging",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
    ))
    assert res["library_id"] == "LB9"
    assert res["build_id"] == "BLD9"
    assert res["status"] == "succeeded"
    assert res["environment_id"] == "ENdev1"  # resolved from the single staging env
    assert captured["env_rel"]["data"] == {"id": "ENdev1", "type": "environments"}
    # Created resources AND the alloy+core dependencies (NOT unrelated extensions) attach,
    # each via its own typed relationship endpoint, each HEAD-revised.
    assert [r["id"] for r in captured["rules"]] == ["RL1"]
    assert [r["id"] for r in captured["data_elements"]] == ["DE1"]
    assert {r["id"] for r in captured["extensions"]} == {"EXalloy1", "EXcore1"}
    all_rows = captured["rules"] + captured["data_elements"] + captured["extensions"]
    assert all(r["meta"] == {"action": "revise"} for r in all_rows)


def test_build_and_publish_explicit_environment_id_skips_lookup(adobe_http_mock, aep_credentials):
    # No "/environments" route: an env-listing call would return 404 and fail the run.
    adobe_http_mock(routes={
        "relationships/": (200, {}),   # environment PATCH + typed resource POSTs
        "/extensions": (200, _EXTENSIONS),
        "/builds": (201, {"data": {"id": "BLD9", "attributes": {"status": "succeeded"}}}),
        "/libraries": (201, {"data": {"id": "LB9"}}),
    })
    res = asyncio.run(_service().build_and_publish_websdk(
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
    res = asyncio.run(_service().build_and_publish_websdk(
        "tok", aep_credentials, "PR1", "staging", poll_interval_s=0.01,
    ))
    assert res["status"] == "succeeded"
    assert calls["status_gets"] >= 2  # actually polled past 'pending'


def test_build_and_publish_failed_build_raises_502(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "relationships/environment": (200, {}),
        "/environments": (200, _ENVIRONMENTS),
        "/builds": (201, {"data": {"id": "BLD9", "attributes": {"status": "failed"}}}),
        "/libraries": (201, {"data": {"id": "LB9"}}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 502


def test_build_and_publish_rollback_reuses_library_and_removes_resources(adobe_http_mock, aep_credentials):
    import httpx

    captured = {}

    # The library's relationship rows hold REVISION ids (not the original resource ids) — the
    # strip must read them and delete exactly those rows (live-verified).
    _REVISIONS = {"rules": "RLrev1", "data_elements": "DErev1", "extensions": "EXrev1"}

    def handler(request):
        url, method = str(request.url), request.method
        for rtype, rev_id in _REVISIONS.items():
            if f"relationships/{rtype}" in url:
                if method == "GET":
                    return httpx.Response(200, json={"data": [{"id": rev_id, "type": rtype}]})
                if method == "DELETE":
                    captured.setdefault("removed", []).extend(json.loads(request.content.decode() or "{}")["data"])
                    return httpx.Response(200, json={})
        if "/builds" in url and method == "POST":
            return httpx.Response(201, json={"data": {"id": "BLD2", "attributes": {"status": "succeeded"}}})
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
    adobe_http_mock(routes={
        "relationships/environment": (200, {}),
        "/environments": (200, _ENVIRONMENTS),
        "/builds": (500, {"error": "boom"}),
        "/libraries": (201, {"data": {"id": "LB9"}}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500
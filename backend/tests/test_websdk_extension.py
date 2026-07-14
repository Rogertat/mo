"""Tests for the Web SDK (alloy) extension install (WBS 2.1).

Unit: pure payload/parse builders. Mock-integration: AutotagService.install_websdk_extension
driven through the mocked Reactor transport (success / idempotent reuse / not-found / error).
NO live Reactor write is fired.
"""

import asyncio
import json

import httpx
import pytest
from fastapi import HTTPException

from core.platform.aep_websdk.extension import (
    ALLOY_DELEGATE_DESCRIPTOR,
    WEBSDK_EXTENSION_DISPLAY_NAME,
    build_websdk_extension_payload,
    build_websdk_extension_settings,
    extract_extension_id,
    find_alloy_instance_name,
    find_extension_package_id,
    find_installed_extension_id,
)


# --------------------------------------------------------------------------- #
# Pure builders
# --------------------------------------------------------------------------- #
def test_settings_bind_datastream_across_environments():
    settings = build_websdk_extension_settings("ds-9", "ORG@AdobeOrg")
    inst = settings["instances"][0]
    assert inst["name"] == "alloy"
    assert inst["edgeConfigId"] == "ds-9"
    assert inst["stagingEdgeConfigId"] == "ds-9"
    assert inst["developmentEdgeConfigId"] == "ds-9"
    assert inst["orgId"] == "ORG@AdobeOrg"


def test_payload_shape():
    settings = build_websdk_extension_settings("ds-9", "ORG")
    payload = build_websdk_extension_payload("EP_alloy", settings)
    data = payload["data"]
    assert data["type"] == "extensions"
    assert data["attributes"]["delegate_descriptor_id"] == ALLOY_DELEGATE_DESCRIPTOR
    # settings is a JSON string carrying the datastream id
    assert json.loads(data["attributes"]["settings"])["instances"][0]["edgeConfigId"] == "ds-9"
    assert data["relationships"]["extension_package"]["data"]["id"] == "EP_alloy"


def test_find_extension_package_id():
    body = {"data": [
        {"id": "EPx", "attributes": {"name": "core"}},
        {"id": "EP_alloy", "attributes": {"name": "adobe-alloy"}},
    ]}
    assert find_extension_package_id(body) == "EP_alloy"
    assert find_extension_package_id({"data": []}) == ""
    assert find_extension_package_id("nope") == ""


def test_find_alloy_instance_name_reads_configured_instance():
    # The send-event action's instanceName must match the alloy extension's configured instance
    # (live sample: "alloy"). Parsed from the property's extensions listing settings JSON.
    body = {"data": [
        {"id": "EXcore", "attributes": {"name": "core", "settings": "{}"}},
        {"id": "EXalloy", "attributes": {
            "name": "adobe-alloy",
            "delegate_descriptor_id": ALLOY_DELEGATE_DESCRIPTOR,
            "settings": json.dumps({"instances": [{"name": "myAlloy", "edgeConfigId": "ds-1"}]}),
        }},
    ]}
    assert find_alloy_instance_name(body, "EXalloy") == "myAlloy"
    assert find_alloy_instance_name(body) == "myAlloy"  # falls back to delegate/name match


def test_find_alloy_instance_name_defaults_to_alloy():
    # Unreadable/missing settings, or no alloy row at all -> safe default "alloy".
    assert find_alloy_instance_name({"data": []}) == "alloy"
    assert find_alloy_instance_name("nope") == "alloy"
    broken = {"data": [{"id": "EXalloy", "attributes": {
        "name": "adobe-alloy", "settings": "not-json",
    }}]}
    assert find_alloy_instance_name(broken, "EXalloy") == "alloy"


@pytest.mark.parametrize("body,expected", [
    ({"data": {"id": "EX1"}}, "EX1"),
    ({"data": [{"id": "EX2"}]}, "EX2"),
    ({"id": "EX3"}, "EX3"),
    ({}, ""),
    ("x", ""),
])
def test_extract_extension_id(body, expected):
    assert extract_extension_id(body) == expected


def test_find_installed_extension_id():
    body = {"data": [
        {"id": "EXother", "attributes": {"delegate_descriptor_id": "core::extensionConfiguration::config"}},
        {"id": "EXalloy", "attributes": {"delegate_descriptor_id": ALLOY_DELEGATE_DESCRIPTOR}},
    ]}
    assert find_installed_extension_id(body) == "EXalloy"
    assert find_installed_extension_id({"data": []}) == ""


# --------------------------------------------------------------------------- #
# Mock-integration via mocked Reactor transport
# --------------------------------------------------------------------------- #
def _service():
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


_ALLOY_PKG = {"data": [{"id": "EP_alloy", "attributes": {"name": "adobe-alloy"}}]}


def test_install_success(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "extension_packages": (200, _ALLOY_PKG),
        "/extensions": (201, {"data": {"id": "EX123"}}),
    })
    res = asyncio.run(_service().install_websdk_extension("tok", aep_credentials, "PR1", "ds-9"))
    assert res["extension_id"] == "EX123"
    assert res["package_id"] == "EP_alloy"
    assert res["datastream_id"] == "ds-9"
    assert res["name"] == WEBSDK_EXTENSION_DISPLAY_NAME


def test_install_idempotent_reuse(adobe_http_mock, aep_credentials):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "extension_packages" in url:
            return httpx.Response(200, json=_ALLOY_PKG)
        if "/extensions" in url and request.method == "POST":
            return httpx.Response(409, json={"errors": [{"detail": "extension already exists"}]})
        if "/extensions" in url and request.method == "GET":
            return httpx.Response(200, json={"data": [
                {"id": "EXexist", "attributes": {"delegate_descriptor_id": ALLOY_DELEGATE_DESCRIPTOR}}
            ]})
        return httpx.Response(404, json={})

    adobe_http_mock(handler)
    res = asyncio.run(_service().install_websdk_extension("tok", aep_credentials, "PR1", "ds-9"))
    assert res["extension_id"] == "EXexist"
    assert res["reused"] is True


def test_install_package_not_found_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"extension_packages": (200, {"data": []})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().install_websdk_extension("tok", aep_credentials, "PR1", "ds-9"))
    assert exc.value.status_code == 404


def test_install_server_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "extension_packages": (200, _ALLOY_PKG),
        "/extensions": (500, {"error": "boom"}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().install_websdk_extension("tok", aep_credentials, "PR1", "ds-9"))
    assert exc.value.status_code == 500

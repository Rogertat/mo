"""End-to-end cloud <-> tag link tests (WBS 2.6).

Proves the cloud datastream id (1.5) lands in the alloy extension's edgeConfigId
(2.1) — the substantive 'data link' — and the manifest link checker confirms it.
NO live write is fired.
"""

import asyncio
import json

import httpx

from core.platform.aep_websdk.aep_client import MockAEPClient
from core.platform.aep_websdk.cloud_setup import run_aep_cloud_setup
from core.platform.aep_websdk.tag_link import verify_datastream_link


def _service():
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


# --------------------------------------------------------------------------- #
# verify_datastream_link (pure)
# --------------------------------------------------------------------------- #
def test_link_ok_when_cloud_and_tag_datastream_match():
    manifest = {"datastream_id": "ds-1", "extension_id": "EX1", "tags": {"datastream_id": "ds-1"}}
    res = verify_datastream_link(manifest)
    assert res["linked"] is True
    assert res["datastream_id"] == "ds-1"


def test_link_fails_on_mismatch():
    manifest = {"datastream_id": "ds-1", "extension_id": "EX1", "tags": {"datastream_id": "ds-2"}}
    res = verify_datastream_link(manifest)
    assert res["linked"] is False
    assert any("different datastream" in i for i in res["issues"])


def test_link_fails_without_extension():
    res = verify_datastream_link({"datastream_id": "ds-1"})
    assert res["linked"] is False
    assert any("extension" in i for i in res["issues"])


def test_link_fails_without_datastream():
    res = verify_datastream_link({"extension_id": "EX1"})
    assert res["linked"] is False


def test_link_assumes_match_when_tag_datastream_absent():
    # tags manifest omits datastream -> assume the cloud one was used.
    res = verify_datastream_link({"datastream_id": "ds-1", "extension_id": "EX1", "tags": {}})
    assert res["linked"] is True


# --------------------------------------------------------------------------- #
# End-to-end: cloud datastream id -> alloy extension edgeConfigId
# --------------------------------------------------------------------------- #
def test_cloud_datastream_flows_into_alloy_edge_config(adobe_http_mock, aep_credentials):
    cloud = asyncio.run(
        run_aep_cloud_setup(
            MockAEPClient(tenant_id="_acme"),
            project_title="Acme",
            selected_modules={"form": True},
            sandbox_name="xerago3",
        )
    )
    datastream_id = cloud["datastream_id"]
    assert datastream_id

    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "extension_packages" in url:
            return httpx.Response(200, json={"data": [{"id": "EP_alloy", "attributes": {"name": "adobe-alloy"}}]})
        if "/extensions" in url and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            captured["settings"] = json.loads(body["data"]["attributes"]["settings"])
            return httpx.Response(201, json={"data": {"id": "EX_e2e"}})
        return httpx.Response(404, json={"url": url})

    adobe_http_mock(handler)
    result = asyncio.run(
        _service().install_websdk_extension("tok", aep_credentials, "PR1", datastream_id)
    )

    # The extension was created bound to the SAME datastream the cloud step produced.
    assert result["extension_id"] == "EX_e2e"
    assert captured["settings"]["instances"][0]["edgeConfigId"] == datastream_id

    # And the manifest link checker confirms the end-to-end link.
    manifest = {**cloud, "extension_id": result["extension_id"], "tags": {"datastream_id": datastream_id}}
    assert verify_datastream_link(manifest)["linked"] is True

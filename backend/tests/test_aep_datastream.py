"""Tests for AEP datastream creation + dataset binding — the "data link" (WBS 1.5).

Unit: pure payload/parse builders. Mock-integration: AutotagService.create_aep_datastream
driven through the shared httpx mock transport (success / idempotent reuse / error).
"""

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from services.aep_datastream import (
    AEP_SERVICE_KEY,
    build_aep_service_settings,
    build_datastream_payload,
    datastream_result,
    extract_datastream_id,
    find_datastream_id_by_name,
)


# --------------------------------------------------------------------------- #
# Pure builders
# --------------------------------------------------------------------------- #
def test_aep_service_settings_enables_and_binds_dataset():
    settings = build_aep_service_settings("dataset-1")
    assert settings == {"enabled": True, "datasets": {"event": {"datasetId": "dataset-1"}}}


def test_aep_service_settings_includes_schema_when_given():
    settings = build_aep_service_settings("dataset-1", schema_id="schema-9")
    assert settings["datasets"]["event"]["schemaId"] == "schema-9"


def test_datastream_payload_shape():
    payload = build_datastream_payload("Acme DS", "dataset-1", schema_id="schema-9")
    assert payload["name"] == "Acme DS"
    assert payload["title"] == "Acme DS"
    service = payload["settings"][AEP_SERVICE_KEY]
    assert service["enabled"] is True
    assert service["datasets"]["event"]["datasetId"] == "dataset-1"
    assert service["datasets"]["event"]["schemaId"] == "schema-9"


@pytest.mark.parametrize("body,expected", [
    ({"id": "x"}, "x"),
    ({"_id": "y"}, "y"),
    ({"configId": "c"}, "c"),
    ({"datastreamId": "d"}, "d"),
    ({"data": {"id": "z"}}, "z"),
    ({}, ""),
    ("not-a-dict", ""),
])
def test_extract_datastream_id(body, expected):
    assert extract_datastream_id(body) == expected


def test_find_datastream_id_by_name_variants():
    assert find_datastream_id_by_name({"data": [{"id": "a", "name": "DS One"}]}, "DS One") == "a"
    assert find_datastream_id_by_name({"_embedded": {"results": [{"id": "b", "title": "DS Two"}]}}, "DS Two") == "b"
    assert find_datastream_id_by_name({"results": [{"id": "c", "name": "DS Three"}]}, "DS Three") == "c"
    assert find_datastream_id_by_name({"data": [{"id": "a", "name": "Other"}]}, "DS One") == ""
    assert find_datastream_id_by_name({}, "DS One") == ""


def test_datastream_result_shape():
    res = datastream_result("ds1", "Acme DS", "dataset-1")
    assert res == {
        "id": "ds1",
        "datastream_id": "ds1",
        "name": "Acme DS",
        "datasetId": "dataset-1",
        "aep_service_enabled": True,
    }
    assert datastream_result("ds1", "n", "d", reused=True)["reused"] is True


# --------------------------------------------------------------------------- #
# Mock-integration: AutotagService.create_aep_datastream via mocked transport
# --------------------------------------------------------------------------- #
def _service():
    from autotag_main import AutotagService

    return AutotagService()


def test_create_datastream_success(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"edge/configs": (201, {"id": "ds123"})})
    res = asyncio.run(
        _service().create_aep_datastream("tok", aep_credentials, "xerago3", "My DS", "dataset-1", "schema-1")
    )
    assert res["id"] == "ds123"
    assert res["datastream_id"] == "ds123"
    assert res["aep_service_enabled"] is True
    assert res["datasetId"] == "dataset-1"


def test_create_datastream_idempotent_reuse(adobe_http_mock, aep_credentials):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(409, json={"error": "datastream already exists"})
        return httpx.Response(200, json={"data": [{"id": "dsEXIST", "name": "My DS"}]})

    adobe_http_mock(handler)
    res = asyncio.run(
        _service().create_aep_datastream("tok", aep_credentials, "xerago3", "My DS", "dataset-1")
    )
    assert res["id"] == "dsEXIST"
    assert res["reused"] is True


def test_create_datastream_server_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"edge/configs": (500, {"error": "boom"})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _service().create_aep_datastream("tok", aep_credentials, "xerago3", "My DS", "dataset-1")
        )
    assert exc.value.status_code == 500

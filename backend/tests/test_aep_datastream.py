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
    EDGE_METADATA_API_KEY,
    build_aep_service_settings,
    build_datastream_payload,
    build_edge_metadata_list_headers,
    datastream_result,
    extract_datastream_id,
    find_datastream_id_by_name,
    next_datastreams_page_start,
    parse_platform_datastreams,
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


def test_parse_platform_datastreams_normalizes_rows():
    body = {
        "data": [
            {"id": "9a341bf7-c215-4e44-9818-caea13c70e36", "name": "Telecom - Datastream"},
            {"id": "c015ad57-f769-4bbc-9583-073cc37a05a4", "title": "Training_AEP_Datastream"},
            {"id": "9a341bf7-c215-4e44-9818-caea13c70e36", "name": "duplicate dropped"},
            {"title": "no id -> dropped"},
        ]
    }
    rows = parse_platform_datastreams(body)
    assert rows == [
        {"id": "9a341bf7-c215-4e44-9818-caea13c70e36", "name": "Telecom - Datastream"},
        {"id": "c015ad57-f769-4bbc-9583-073cc37a05a4", "name": "Training_AEP_Datastream"},
    ]
    assert parse_platform_datastreams({}) == []


def test_parse_platform_datastreams_reads_edge_metadata_records():
    body = {
        "_embedded": {
            "records": [
                {
                    "data": {"title": "Telecom - Datastream"},
                    "_links": {
                        "self": {
                            "href": "/metadata/namespaces/edge/datasets/datastreams/records/9a341bf7-c215-4e44-9818-caea13c70e36",
                        }
                    },
                },
                {
                    "data": {
                        "id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
                        "title": "Training_AEP_Datastream",
                    }
                },
            ]
        }
    }
    rows = parse_platform_datastreams(body)
    assert rows == [
        {"id": "9a341bf7-c215-4e44-9818-caea13c70e36", "name": "Telecom - Datastream"},
        {"id": "c015ad57-f769-4bbc-9583-073cc37a05a4", "name": "Training_AEP_Datastream"},
    ]


def test_next_datastreams_page_start():
    assert next_datastreams_page_start({"_page": {"next": "abc123"}}) == "abc123"
    assert next_datastreams_page_start({
        "_links": {"next": {"href": "/metadata/namespaces/edge/datasets/datastreams/records/?start=token99&limit=100"}}
    }) == "token99"
    assert next_datastreams_page_start({"_page": {}}) == ""
    assert next_datastreams_page_start({}) == ""


def test_build_edge_metadata_list_headers_uses_activation_dtm():
    headers = build_edge_metadata_list_headers("tok", "org@AdobeOrg", "xerago3")
    assert headers["Authorization"] == "Bearer tok"
    assert headers["x-api-key"] == EDGE_METADATA_API_KEY
    assert headers["x-gw-ims-org-id"] == "org@AdobeOrg"
    assert headers["x-sandbox-name"] == "xerago3"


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

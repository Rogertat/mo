"""Tests for AEP datastream creation + dataset binding — the "data link" (WBS 1.5).

Unit: pure payload/parse builders. Mock-integration: AutotagService.create_aep_datastream
driven through the shared httpx mock transport (success / idempotent reuse / error).
"""

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from core.platform.aep_websdk.datastream import (
    AEP_SERVICE_KEY,
    EDGE_METADATA_API_KEY,
    aep_binding_already_matches,
    build_aep_service_settings,
    build_datastream_aep_binding_patch_payload,
    build_datastream_payload,
    build_edge_metadata_list_headers,
    datastream_bind_result,
    datastream_result,
    datastream_uses_event_array_format,
    extract_datastream_id,
    find_datastream_id_by_name,
    merge_aep_service_event_binding,
    merge_datastream_settings_for_put,
    merge_edge_record_for_put,
    next_datastreams_page_start,
    normalize_catalog_dataset_id,
    parse_datastream_aep_event_binding,
    parse_platform_datastreams,
)


# --------------------------------------------------------------------------- #
# Catalog dataset id normalization ("@/dataSets/<id>" reference vs bare id)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("raw,expected", [
    ("@/dataSets/6a4e3b5207e6a8220d1b86d3", "6a4e3b5207e6a8220d1b86d3"),
    ("@/datasets/abc", "abc"),
    ("/dataSets/abc/views/v1", "abc"),
    ("6a4e3b5207e6a8220d1b86d3", "6a4e3b5207e6a8220d1b86d3"),
    ("  6a4e3b5207e6a8220d1b86d3  ", "6a4e3b5207e6a8220d1b86d3"),
    ("", ""),
    (None, ""),
])
def test_normalize_catalog_dataset_id(raw, expected):
    assert normalize_catalog_dataset_id(raw) == expected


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


def test_parse_datastream_aep_event_binding_reads_array_primary_event():
    body = {
        "data": {
            "settings": {
                AEP_SERVICE_KEY: {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {"datasetId": "override-ds"},
                            {"datasetId": "primary-ds", "schemaId": "schema-1", "primary": True},
                        ]
                    },
                }
            }
        }
    }
    assert parse_datastream_aep_event_binding(body) == {
        "enabled": True,
        "dataset_id": "primary-ds",
        "schema_id": "schema-1",
    }
    assert datastream_uses_event_array_format(body) is True


def test_build_aep_service_settings_supports_event_array():
    settings = build_aep_service_settings("ds-1", schema_id="schema-1", use_event_array=True)
    assert settings["datasets"]["event"] == [
        {"datasetId": "ds-1", "schemaId": "schema-1", "primary": True}
    ]


def test_build_aep_service_settings_uses_xdm_schema_for_edge_metadata():
    settings = build_aep_service_settings(
        "ds-1",
        schema_id="https://ns.adobe.com/x/schemas/1",
        use_event_array=True,
        use_xdm_schema_field=True,
    )
    event = settings["datasets"]["event"][0]
    assert event["xdmSchema"] == "https://ns.adobe.com/x/schemas/1"
    assert "schemaId" not in event


def test_parse_datastream_aep_event_binding_reads_xdm_schema():
    body = {
        "data": {
            "settings": {
                AEP_SERVICE_KEY: {
                    "enabled": True,
                    "datasets": {
                        "event": [
                            {
                                "datasetId": "ds-abc",
                                "xdmSchema": "https://ns.adobe.com/x/schemas/1",
                                "primary": True,
                            }
                        ]
                    },
                }
            }
        }
    }
    assert parse_datastream_aep_event_binding(body) == {
        "enabled": True,
        "dataset_id": "ds-abc",
        "schema_id": "https://ns.adobe.com/x/schemas/1",
    }


def test_parse_datastream_aep_event_binding_reads_event_dataset():
    body = {
        "settings": {
            AEP_SERVICE_KEY: {
                "enabled": True,
                "datasets": {
                    "event": {
                        "datasetId": "ds-abc",
                        "schemaId": "https://ns.adobe.com/x/schemas/1",
                    }
                },
            }
        }
    }
    assert parse_datastream_aep_event_binding(body) == {
        "enabled": True,
        "dataset_id": "ds-abc",
        "schema_id": "https://ns.adobe.com/x/schemas/1",
    }


def test_aep_binding_already_matches():
    body = {
        "settings": {
            AEP_SERVICE_KEY: {
                "enabled": True,
                "datasets": {"event": {"datasetId": "ds-1", "schemaId": "schema-1"}},
            }
        }
    }
    assert aep_binding_already_matches(body, "ds-1", "schema-1") is True
    assert aep_binding_already_matches(body, "ds-2", "schema-1") is False
    xdm_body = {
        "settings": {
            AEP_SERVICE_KEY: {
                "enabled": True,
                "datasets": {
                    "event": {
                        "datasetId": "ds-1",
                        "xdmSchema": "schema-1",
                    }
                },
            }
        }
    }
    assert aep_binding_already_matches(xdm_body, "ds-1", "schema-1") is True


def test_build_datastream_aep_binding_patch_payload():
    payload = build_datastream_aep_binding_patch_payload("ds-1", schema_id="schema-1")
    service = payload["settings"][AEP_SERVICE_KEY]
    assert service["datasets"]["event"]["datasetId"] == "ds-1"
    assert service["datasets"]["event"]["schemaId"] == "schema-1"


def test_merge_datastream_settings_for_put_preserves_name():
    merged = merge_datastream_settings_for_put(
        {"name": "Training DS", "settings": {"other": {"enabled": True}}},
        "ds-new",
        schema_id="schema-new",
    )
    assert merged["name"] == "Training DS"
    assert merged["settings"]["other"]["enabled"] is True
    assert merged["settings"][AEP_SERVICE_KEY]["datasets"]["event"]["datasetId"] == "ds-new"


# --------------------------------------------------------------------------- #
# Mock-integration: AutotagService.create_aep_datastream via mocked transport
# --------------------------------------------------------------------------- #
def _service():
    from core.deploy.orchestrator import AutotagService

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


def test_merge_aep_service_event_binding_converts_legacy_object_to_primary_array():
    merged = merge_aep_service_event_binding(
        {
            "enabled": True,
            "datasets": {
                "event": {
                    "datasetId": "old-ds",
                    "schemaId": "old-schema",
                }
            },
        },
        "ds-new",
        schema_id="https://ns.adobe.com/x/schemas/1",
        use_xdm_schema_field=True,
    )
    event = merged["datasets"]["event"]
    assert isinstance(event, list)
    assert event[0]["datasetId"] == "ds-new"
    assert event[0]["xdmSchema"] == "https://ns.adobe.com/x/schemas/1"
    assert event[0]["primary"] is True


def test_merge_aep_service_event_binding_updates_primary_row_in_array():
    merged = merge_aep_service_event_binding(
        {
            "enabled": True,
            "datasets": {
                "event": [
                    {"datasetId": "secondary-ds", "primary": False},
                    {"datasetId": "old-primary", "xdmSchema": "old-schema", "primary": True},
                ]
            },
        },
        "ds-new",
        schema_id="https://ns.adobe.com/x/schemas/1",
        use_xdm_schema_field=True,
    )
    event = merged["datasets"]["event"]
    assert len(event) == 2
    assert event[0]["datasetId"] == "secondary-ds"
    assert event[0]["primary"] is False
    assert event[1]["datasetId"] == "ds-new"
    assert event[1]["xdmSchema"] == "https://ns.adobe.com/x/schemas/1"
    assert event[1]["primary"] is True


def test_merge_edge_record_for_put_uses_xdm_schema():
    merged = merge_edge_record_for_put(
        {
            "data": {
                "id": "c015ad57-f769-4bbc-9583-073cc37a05a4",
                "settings": {
                    AEP_SERVICE_KEY: {
                        "enabled": True,
                        "datasets": {"event": [{"datasetId": "old-ds", "primary": True}]},
                    }
                },
            }
        },
        "ds-new",
        schema_id="https://ns.adobe.com/x/schemas/1",
        use_event_array=True,
    )
    event = merged["data"]["settings"][AEP_SERVICE_KEY]["datasets"]["event"][0]
    assert event["datasetId"] == "ds-new"
    assert event["xdmSchema"] == "https://ns.adobe.com/x/schemas/1"
    assert "schemaId" not in event


def test_merge_event_binding_preserves_flow_id_for_same_dataset():
    # The Data Collection UI provisions a flowId on the primary event row; updating
    # the same dataset (e.g. stamping the schema) must not clobber it.
    aep = merge_aep_service_event_binding(
        {
            "enabled": True,
            "datasets": {
                "event": [{"datasetId": "ds-1", "primary": True, "flowId": "flow-9"}]
            },
        },
        "ds-1",
        schema_id="https://ns.adobe.com/x/schemas/2",
        use_xdm_schema_field=True,
    )
    row = aep["datasets"]["event"][0]
    assert row["flowId"] == "flow-9"
    assert row["datasetId"] == "ds-1"
    assert row["xdmSchema"] == "https://ns.adobe.com/x/schemas/2"
    assert row["primary"] is True


def test_merge_event_binding_drops_flow_id_when_dataset_changes():
    aep = merge_aep_service_event_binding(
        {
            "enabled": True,
            "datasets": {
                "event": [{"datasetId": "ds-old", "primary": True, "flowId": "flow-9"}]
            },
        },
        "ds-new",
        schema_id="https://ns.adobe.com/x/schemas/2",
        use_xdm_schema_field=True,
    )
    row = aep["datasets"]["event"][0]
    assert "flowId" not in row
    assert row["datasetId"] == "ds-new"


def test_bind_datastream_success(adobe_http_mock, aep_credentials):
    ds_id = "c015ad57-f769-4bbc-9583-073cc37a05a4"
    captured: dict = {}
    bound_event = [
        {
            "datasetId": "dataset-new",
            "xdmSchema": "schema-new",
            "primary": True,
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "edge.adobe.io" in url and ds_id in url and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": ds_id,
                        "title": "Training DS",
                        "settings": {
                            AEP_SERVICE_KEY: {
                                "enabled": True,
                                "datasets": {
                                    "event": bound_event if captured.get("bound") else [
                                        {"datasetId": "old-ds", "primary": True}
                                    ]
                                },
                            }
                        },
                    }
                },
            )
        if "edge.adobe.io" in url and ds_id in url and request.method in ("PATCH", "PUT"):
            captured["body"] = request.content.decode("utf-8")
            captured["bound"] = True
            return httpx.Response(200, json={"data": {"id": ds_id}})
        return httpx.Response(404, json={"error": "not found"})

    adobe_http_mock(handler)
    res = asyncio.run(
        _service().bind_aep_datastream_dataset(
            "tok",
            aep_credentials,
            "xerago3",
            ds_id,
            "dataset-new",
            "schema-new",
        )
    )
    assert res["datastream_id"] == ds_id
    assert res["datasetId"] == "dataset-new"
    assert res["bound"] is True
    assert res["via"] == "edge_metadata"
    assert "xdmSchema" in (captured.get("body") or "")
    assert "schemaId" not in (captured.get("body") or "")
    assert '"primary":true' in (captured.get("body") or "").lower().replace(" ", "")


def test_bind_datastream_normalizes_catalog_reference_id(adobe_http_mock, aep_credentials):
    # A "@/dataSets/<id>" reference passed in must be written (and verified) as the bare id.
    ds_id = "c015ad57-f769-4bbc-9583-073cc37a05a4"
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "edge.adobe.io" in url and ds_id in url and request.method == "GET":
            event = (
                [{"datasetId": "dataset-new", "xdmSchema": "schema-new", "primary": True}]
                if captured.get("bound")
                else [{"datasetId": "old-ds", "primary": True}]
            )
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": ds_id,
                        "settings": {
                            AEP_SERVICE_KEY: {"enabled": True, "datasets": {"event": event}}
                        },
                    }
                },
            )
        if "edge.adobe.io" in url and ds_id in url and request.method in ("PATCH", "PUT"):
            captured["body"] = request.content.decode("utf-8")
            captured["bound"] = True
            return httpx.Response(200, json={"data": {"id": ds_id}})
        return httpx.Response(404, json={"error": "not found"})

    adobe_http_mock(handler)
    res = asyncio.run(
        _service().bind_aep_datastream_dataset(
            "tok",
            aep_credentials,
            "xerago3",
            ds_id,
            "@/dataSets/dataset-new",
            "schema-new",
        )
    )
    assert res["datasetId"] == "dataset-new"
    assert res["bound"] is True
    assert '"datasetId": "dataset-new"' in (captured.get("body") or "").replace('":"', '": "')
    assert "@/dataSets" not in (captured.get("body") or "")


def test_bind_datastream_rejects_unnormalizable_reference(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _service().bind_aep_datastream_dataset(
                "tok",
                aep_credentials,
                "xerago3",
                "c015ad57-f769-4bbc-9583-073cc37a05a4",
                "@/weird/reference",
                "",
            )
        )
    assert exc.value.status_code == 400
    assert "reference" in str(exc.value.detail)


def test_bind_datastream_idempotent_when_already_bound(adobe_http_mock, aep_credentials):
    ds_id = "c015ad57-f769-4bbc-9583-073cc37a05a4"

    def handler(request: httpx.Request) -> httpx.Response:
        if "edge.adobe.io" in str(request.url) and ds_id in str(request.url) and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": ds_id,
                        "settings": {
                            AEP_SERVICE_KEY: {
                                "enabled": True,
                                "datasets": {
                                    "event": [
                                        {
                                            "datasetId": "dataset-1",
                                            "schemaId": "schema-1",
                                            "primary": True,
                                        }
                                    ]
                                },
                            }
                        },
                    }
                },
            )
        return httpx.Response(500, json={"error": "should not write"})

    adobe_http_mock(handler)
    res = asyncio.run(
        _service().bind_aep_datastream_dataset(
            "tok", aep_credentials, "xerago3", ds_id, "dataset-1", "schema-1"
        )
    )
    assert res["reused"] is True
    assert res["bound"] is True
    assert res["via"] == "edge_metadata"

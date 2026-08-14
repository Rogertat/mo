"""Mock-integration tests for the AEP cloud setup sequence (WBS 1.4).

Drives datatypes -> field group -> schema -> dataset through the AEPClient
interface using MockAEPClient (simulated) and a fake live client, with no
network and no database.
"""

import asyncio
from unittest.mock import AsyncMock

import pytest

from core.platform.aep_websdk.aep_client import MockAEPClient, RealAEPClient
from core.platform.aep_websdk.cloud_setup import (
    ensure_aep_web_event_schema_for_connect,
    extract_dataset_id,
    run_aep_cloud_setup,
)

ALL_MODULES = {"form": True, "search": True, "webInteraction": True}


def _run(coro):
    return asyncio.run(coro)


def _record():
    calls = []

    async def on_step(step_id, status, result):
        calls.append((step_id, status, result))

    return calls, on_step


# --------------------------------------------------------------------------- #
# ensure_aep_web_event_schema_for_connect
# --------------------------------------------------------------------------- #
def test_ensure_schema_reuses_saved_binding():
    client = MockAEPClient(tenant_id="_acme")
    service = AsyncMock()
    result = _run(
        ensure_aep_web_event_schema_for_connect(
            aep_client=client,
            autotag_service=service,
            access_token="tok",
            launch_credentials=object(),
            property_id="PR1",
            project_title="Acme",
            selected_modules=ALL_MODULES,
            existing_binding={
                "id": "https://ns.adobe.com/x/schemas/saved",
                "version": "2.0",
                "dataset_id": "67890abc",
            },
        )
    )
    assert result["schema_id"] == "https://ns.adobe.com/x/schemas/saved"
    assert result["schema_version"] == "2.0"
    assert result["dataset_id"] == "67890abc"
    assert result["created"] is False
    service.find_xdm_schema_binding_on_property.assert_not_called()


def test_ensure_schema_reuse_normalizes_saved_dataset_reference():
    # Configs saved before the "@/dataSets/<id>" fix carry the reference path; the
    # reuse path must return the bare id so the route re-stamps a healed value.
    client = MockAEPClient(tenant_id="_acme")
    service = AsyncMock()
    result = _run(
        ensure_aep_web_event_schema_for_connect(
            aep_client=client,
            autotag_service=service,
            access_token="tok",
            launch_credentials=object(),
            property_id="PR1",
            project_title="Acme",
            selected_modules=ALL_MODULES,
            existing_binding={
                "id": "https://ns.adobe.com/x/schemas/saved",
                "version": "2.0",
                "dataset_id": "@/dataSets/6a4e3b5207e6a8220d1b86d3",
            },
        )
    )
    assert result["dataset_id"] == "6a4e3b5207e6a8220d1b86d3"
    assert result["source"] == "saved_config"


def test_ensure_binding_normalizes_dataset_reference_before_bind():
    from core.platform.aep_websdk.cloud_setup import ensure_property_datastream_aep_binding

    class _BindClient:
        is_mock = False

        def __init__(self):
            self.calls = []

        async def bind_datastream_dataset(self, ds_id, dataset_id, schema_id):
            self.calls.append((ds_id, dataset_id, schema_id))
            return {"bound": True, "datasetId": dataset_id}

    client = _BindClient()
    result = _run(
        ensure_property_datastream_aep_binding(
            aep_client=client,
            datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
            dataset_id="@/dataSets/6a4e3b5207e6a8220d1b86d3",
            schema_id="https://ns.adobe.com/x/schemas/1",
        )
    )
    assert client.calls == [
        (
            "c015ad57-f769-4bbc-9583-073cc37a05a4",
            "6a4e3b5207e6a8220d1b86d3",
            "https://ns.adobe.com/x/schemas/1",
        )
    ]
    assert result["bound"] is True


def test_ensure_schema_creates_dataset_when_schema_saved_but_dataset_missing():
    client = MockAEPClient(tenant_id="_acme")
    service = AsyncMock()
    result = _run(
        ensure_aep_web_event_schema_for_connect(
            aep_client=client,
            autotag_service=service,
            access_token="tok",
            launch_credentials=object(),
            property_id="PR1",
            project_title="Acme",
            selected_modules=ALL_MODULES,
            existing_binding={
                "id": "https://ns.adobe.com/x/schemas/saved",
                "version": "2.0",
            },
        )
    )
    assert result["schema_id"] == "https://ns.adobe.com/x/schemas/saved"
    assert result["dataset_id"]
    assert result["created"] is True


def test_ensure_schema_creates_when_missing():
    client = MockAEPClient(tenant_id="_acme")
    service = AsyncMock()
    service.find_xdm_schema_binding_on_property = AsyncMock(return_value={})
    result = _run(
        ensure_aep_web_event_schema_for_connect(
            aep_client=client,
            autotag_service=service,
            access_token="tok",
            launch_credentials=object(),
            property_id="PR1",
            project_title="Acme",
            selected_modules=ALL_MODULES,
        )
    )
    assert result["created"] is True
    assert result["schema_id"]
    assert result["schema_title"] == "Acme Web Events Schema"
    assert result["tenant_id"] == "_acme"
    assert result["dataset_id"]
    assert result["dataset_name"] == "Acme Web Event Dataset"


# --------------------------------------------------------------------------- #
# MockAEPClient (simulated)
# --------------------------------------------------------------------------- #
def test_mock_full_sequence_returns_manifest():
    client = MockAEPClient(tenant_id="_acme")
    manifest = _run(
        run_aep_cloud_setup(
            client, project_title="Acme", selected_modules=ALL_MODULES, sandbox_name="xerago3"
        )
    )

    assert manifest["flow"] == "aep_websdk"
    assert manifest["mock"] is True
    assert manifest["tenant_id"] == "_acme"
    assert manifest["sandbox_name"] == "xerago3"
    assert set(manifest["datatype_ids"]) == {"form", "search", "webInteraction"}
    assert manifest["fieldgroup_id"]
    assert manifest["schema_id"]
    assert manifest["schema_title"] == "Acme Web Events Schema"
    assert manifest["dataset_id"]
    assert manifest["dataset_name"] == "Acme Web Event Dataset"
    assert manifest["datastream_id"]
    assert manifest["datastream_name"] == "Acme Datastream"


def test_on_step_reports_every_step_running_then_completed():
    calls, on_step = _record()
    _run(
        run_aep_cloud_setup(
            MockAEPClient(), project_title="P", selected_modules=ALL_MODULES, on_step=on_step
        )
    )

    sequence = [(step, status) for step, status, _ in calls]
    assert sequence == [
        ("tenant_id", "running"), ("tenant_id", "completed"),
        ("datatypes", "running"), ("datatypes", "completed"),
        ("fieldgroup", "running"), ("fieldgroup", "completed"),
        ("schema", "running"), ("schema", "completed"),
        ("dataset", "running"), ("dataset", "completed"),
        ("datastream", "running"), ("datastream", "completed"),
    ]
    # Every completed step result carries the mock flag for the UI badge.
    completed_results = [result for _, status, result in calls if status == "completed"]
    assert all(r.get("mock") is True for r in completed_results)


def test_only_selected_modules_create_datatypes():
    manifest = _run(
        run_aep_cloud_setup(
            MockAEPClient(),
            project_title="P",
            selected_modules={"form": True, "search": False, "webInteraction": True},
        )
    )
    assert set(manifest["datatype_ids"]) == {"form", "webInteraction"}


def test_no_modules_still_builds_schema_and_dataset():
    manifest = _run(
        run_aep_cloud_setup(
            MockAEPClient(), project_title="P", selected_modules={}, sandbox_name="sb"
        )
    )
    assert manifest["datatype_ids"] == {}
    assert manifest["fieldgroup_id"]
    assert manifest["schema_id"]
    assert manifest["dataset_id"]


# --------------------------------------------------------------------------- #
# extract_dataset_id
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("payload,expected", [
    ({"id": "ds1"}, "ds1"),
    ({"@id": "ds2"}, "ds2"),
    ({"data": [{"id": "ds3"}]}, "ds3"),
    ({"data": [{"@id": "ds4"}]}, "ds4"),
    ({"data": ["639abc123456789012345678"]}, "639abc123456789012345678"),
    (["639abc123456789012345678"], "639abc123456789012345678"),
    # Catalog create returns the dataset as a reference path — the bare id must come out.
    (["@/dataSets/6a4e3b5207e6a8220d1b86d3"], "6a4e3b5207e6a8220d1b86d3"),
    ({"data": ["@/dataSets/6a4e3b5207e6a8220d1b86d3"]}, "6a4e3b5207e6a8220d1b86d3"),
    ({"id": "@/dataSets/6a4e3b5207e6a8220d1b86d3"}, "6a4e3b5207e6a8220d1b86d3"),
    ({"ds7": {"name": "Localhost Web Event Dataset"}}, "ds7"),
    ({"data": []}, ""),
    ({}, ""),
    ("not-a-dict", ""),
])
def test_extract_dataset_id(payload, expected):
    assert extract_dataset_id(payload) == expected


def test_find_dataset_id_in_catalog_body_prefers_schema_match_then_name():
    from core.platform.aep_websdk.cloud_setup import find_dataset_id_in_catalog_body

    body = {
        "ds-old": {
            "name": "Localhost Web Event Dataset",
            "schemaRef": {"id": "schema-other"},
        },
        "ds-new": {
            "name": "Localhost Web Event Dataset",
            "schemaRef": {"id": "schema-1"},
        },
    }
    assert find_dataset_id_in_catalog_body(
        body, "Localhost Web Event Dataset", schema_id="schema-1"
    ) == "ds-new"
    assert find_dataset_id_in_catalog_body(
        body, "Localhost Web Event Dataset", schema_id="schema-missing"
    ) == "ds-new"


# --------------------------------------------------------------------------- #
# Client-agnostic: a live client yields mock=False and is called correctly
# --------------------------------------------------------------------------- #
def test_live_client_sets_mock_false_and_uses_titles():
    service = AsyncMock()
    service.get_aep_tenant_id.return_value = "_live"
    service.create_aep_datatype.return_value = {"$id": "dt"}
    service.create_aep_fieldgroup.return_value = {"$id": "fg"}
    service.create_aep_web_event_schema.return_value = {"$id": "sc"}
    service.create_aep_web_event_dataset.return_value = {"id": "ds"}
    service.create_aep_datastream.return_value = {"id": "dsx", "datastream_id": "dsx"}

    client = RealAEPClient(service, "tok", "creds", "xerago3")
    manifest = _run(
        run_aep_cloud_setup(
            client, project_title="Acme", selected_modules={"form": True}, sandbox_name="xerago3"
        )
    )

    assert manifest["mock"] is False
    assert manifest["tenant_id"] == "_live"
    assert manifest["datatype_ids"] == {"form": "dt"}
    assert manifest["dataset_id"] == "ds"
    assert manifest["datastream_id"] == "dsx"
    # Datatype title uses the project title + module suffix.
    args = service.create_aep_datatype.await_args
    assert args.args[3] == "Acme Form Details"
    # Schema title flows through.
    assert manifest["schema_title"] == "Acme Web Events Schema"

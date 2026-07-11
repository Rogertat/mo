"""Tests for the AEP client interface + Mock/Real implementations (WBS 0.2).

Covers: mock behaviour & determinism, RealAEPClient delegation to AutotagService
(no network — AsyncMock service), a shared contract both implementations satisfy,
and drop-in compatibility with the orchestrator's ID-extraction logic.
"""

import asyncio
from unittest.mock import AsyncMock

import pytest

from core.platform.aep_websdk.aep_client import (
    MOCK_DATASTREAM_ID,
    AEPClient,
    MockAEPClient,
    RealAEPClient,
)


# --------------------------------------------------------------------------- #
# MockAEPClient
# --------------------------------------------------------------------------- #
def test_mock_is_marked_mock():
    client = MockAEPClient()
    assert client.is_mock is True
    assert client.mode == "mock"


def test_mock_tenant_id_default_and_custom():
    assert asyncio.run(MockAEPClient().get_tenant_id()) == "_mocktenant"
    assert asyncio.run(MockAEPClient(tenant_id="_acme").get_tenant_id()) == "_acme"


def test_mock_datatype_returns_extractable_ids_and_mock_flag():
    res = asyncio.run(MockAEPClient(tenant_id="_acme").create_datatype("Form Details", {"a": 1}))
    assert res["mock"] is True
    assert res["title"] == "Form Details"
    assert res["$id"].startswith("https://ns.adobe.com/acme/datatypes/")
    assert res["meta:altId"].startswith("_acme.datatypes.")


def test_mock_fieldgroup_under_mixins_and_keeps_refs():
    refs = {"form": "https://ns.adobe.com/acme/datatypes/abc"}
    res = asyncio.run(MockAEPClient(tenant_id="_acme").create_fieldgroup("_acme", refs, "Impl Details"))
    assert "/mixins/" in res["$id"]
    assert res["datatype_refs"] == refs
    assert res["mock"] is True


def test_mock_schema_under_schemas_and_keeps_ref():
    res = asyncio.run(MockAEPClient().create_web_event_schema("Web Events Schema", "fg-ref"))
    assert "/schemas/" in res["$id"]
    assert res["fieldgroup_ref"] == "fg-ref"


def test_mock_dataset_has_id():
    res = asyncio.run(MockAEPClient().create_web_event_dataset("Web Event Dataset", "schema-id"))
    assert res["id"]
    assert res["schemaId"] == "schema-id"
    assert res["mock"] is True


def test_mock_datastream_returns_placeholder_and_binding():
    res = asyncio.run(MockAEPClient().create_datastream("Datastream", "dataset-id", "schema-id"))
    assert res["id"] == MOCK_DATASTREAM_ID
    assert res["datastream_id"] == MOCK_DATASTREAM_ID
    assert res["datasetId"] == "dataset-id"
    assert res["aep_service_enabled"] is True
    assert res["mock"] is True


def test_mock_ids_are_deterministic():
    a = asyncio.run(MockAEPClient(tenant_id="_acme").create_datatype("Form Details", {}))
    b = asyncio.run(MockAEPClient(tenant_id="_acme").create_datatype("Form Details", {}))
    assert a["$id"] == b["$id"]
    # Different titles -> different ids.
    c = asyncio.run(MockAEPClient(tenant_id="_acme").create_datatype("Search Details", {}))
    assert a["$id"] != c["$id"]


def test_custom_mock_datastream_id():
    res = asyncio.run(MockAEPClient(datastream_id="ds-123").create_datastream("d", "ds", "sc"))
    assert res["id"] == "ds-123"


# --------------------------------------------------------------------------- #
# RealAEPClient — delegation to AutotagService (no network)
# --------------------------------------------------------------------------- #
_CREDS = object()  # sentinel; RealAEPClient only forwards it


def _real_client(service):
    return RealAEPClient(service, access_token="tok", credentials=_CREDS, sandbox_name="xerago3")


def test_real_is_not_mock():
    assert _real_client(AsyncMock()).is_mock is False
    assert _real_client(AsyncMock()).mode == "live"


def test_real_get_tenant_id_delegates():
    service = AsyncMock()
    service.get_aep_tenant_id.return_value = "_acme"
    assert asyncio.run(_real_client(service).get_tenant_id()) == "_acme"
    service.get_aep_tenant_id.assert_awaited_once_with("tok", _CREDS, "xerago3")


def test_real_create_datatype_delegates_with_args():
    service = AsyncMock()
    service.create_aep_datatype.return_value = {"$id": "DT"}
    res = asyncio.run(_real_client(service).create_datatype("Title", {"p": 1}))
    assert res == {"$id": "DT"}
    service.create_aep_datatype.assert_awaited_once_with("tok", _CREDS, "xerago3", "Title", {"p": 1})


def test_real_create_fieldgroup_delegates_with_args():
    service = AsyncMock()
    service.create_aep_fieldgroup.return_value = {"$id": "FG"}
    refs = {"form": "ref"}
    res = asyncio.run(_real_client(service).create_fieldgroup("_acme", refs, "FG Title"))
    assert res == {"$id": "FG"}
    service.create_aep_fieldgroup.assert_awaited_once_with(
        "tok", _CREDS, "xerago3", "_acme", refs, "FG Title"
    )


def test_real_create_schema_and_dataset_delegate():
    service = AsyncMock()
    service.create_aep_web_event_schema.return_value = {"$id": "SC"}
    service.create_aep_web_event_dataset.return_value = {"id": "DS"}

    schema = asyncio.run(_real_client(service).create_web_event_schema("Schema", "fg"))
    assert schema == {"$id": "SC"}
    service.create_aep_web_event_schema.assert_awaited_once_with("tok", _CREDS, "xerago3", "Schema", "fg")

    dataset = asyncio.run(_real_client(service).create_web_event_dataset("DSName", "SC"))
    assert dataset == {"id": "DS"}
    service.create_aep_web_event_dataset.assert_awaited_once_with("tok", _CREDS, "xerago3", "DSName", "SC")


def test_real_datastream_delegates():
    service = AsyncMock()
    service.create_aep_datastream.return_value = {"id": "DS9", "datastream_id": "DS9"}
    res = asyncio.run(_real_client(service).create_datastream("dsname", "ds", "sc"))
    assert res == {"id": "DS9", "datastream_id": "DS9"}
    service.create_aep_datastream.assert_awaited_once_with("tok", _CREDS, "xerago3", "dsname", "ds", "sc")


# --------------------------------------------------------------------------- #
# Shared contract
# --------------------------------------------------------------------------- #
def test_both_implementations_are_complete_aep_clients():
    # Subclasses with no remaining abstract methods (i.e. fully implemented).
    assert issubclass(MockAEPClient, AEPClient)
    assert issubclass(RealAEPClient, AEPClient)
    assert MockAEPClient.__abstractmethods__ == frozenset()
    assert RealAEPClient.__abstractmethods__ == frozenset()


def _service_returning_realistic_shapes():
    service = AsyncMock()
    service.get_aep_tenant_id.return_value = "_acme"
    service.create_aep_datatype.return_value = {"$id": "https://ns.adobe.com/acme/datatypes/x", "meta:altId": "_acme.datatypes.x"}
    service.create_aep_fieldgroup.return_value = {"$id": "https://ns.adobe.com/acme/mixins/x"}
    service.create_aep_web_event_schema.return_value = {"$id": "https://ns.adobe.com/acme/schemas/x"}
    service.create_aep_web_event_dataset.return_value = {"id": "67890abc"}
    return service


@pytest.mark.parametrize(
    "client_factory",
    [
        lambda: MockAEPClient(tenant_id="_acme"),
        lambda: RealAEPClient(_service_returning_realistic_shapes(), "tok", _CREDS, "xerago3"),
    ],
    ids=["mock", "real"],
)
def test_contract_cloud_chain_yields_extractable_ids(client_factory):
    """Both clients drive the cloud chain and yield IDs the orchestrator can extract."""
    client = client_factory()

    tenant_id = asyncio.run(client.get_tenant_id())
    assert isinstance(tenant_id, str) and tenant_id

    dt = asyncio.run(client.create_datatype("Form Details", {}))
    assert dt.get("$id") or dt.get("meta:altId")  # orchestrator extraction

    fg = asyncio.run(client.create_fieldgroup(tenant_id, {"form": dt.get("$id")}, "Impl Details"))
    fg_id = fg.get("$id") or fg.get("meta:altId")
    assert fg_id

    sc = asyncio.run(client.create_web_event_schema("Web Events Schema", fg_id))
    sc_id = sc.get("$id") or sc.get("meta:altId")
    assert sc_id

    ds = asyncio.run(client.create_web_event_dataset("Web Event Dataset", sc_id))
    ds_id = ds.get("id") or ds.get("@id")
    assert ds_id

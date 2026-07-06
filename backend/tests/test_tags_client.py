"""Tests for the Tags/Launch client interface + Mock/Real + factory (WBS 2.0.a)."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from env_defaults import env_tags_mode
from services.tags_client import (
    WEBSDK_EXTENSION_NAME,
    MockTagsClient,
    RealTagsClient,
    TagsClient,
    get_tags_client,
)

_CREDS = object()


def _run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------- #
# env_tags_mode
# --------------------------------------------------------------------------- #
def test_tags_mode_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("TAGS_MODE", raising=False)
    assert env_tags_mode() == "mock"


@pytest.mark.parametrize("raw,expected", [
    ("mock", "mock"), ("live", "live"), ("Live", "live"), ("  mock ", "mock"),
    ("auto", "mock"),   # no 'auto' for Tags -> mock
    ("banana", "mock"), ("", "mock"),
])
def test_tags_mode_normalisation(monkeypatch, raw, expected):
    monkeypatch.setenv("TAGS_MODE", raw)
    assert env_tags_mode() == expected


# --------------------------------------------------------------------------- #
# MockTagsClient
# --------------------------------------------------------------------------- #
def test_mock_is_mock():
    assert MockTagsClient().is_mock is True


def test_mock_property_and_extension_carry_datastream():
    client = MockTagsClient()
    prop = _run(client.ensure_property("Acme Web SDK", "acme.com"))
    assert prop["property_id"].startswith("PR")
    assert prop["mock"] is True

    ext = _run(client.install_websdk_extension(prop["property_id"], "ds-123"))
    assert ext["extension_id"].startswith("EX")
    assert ext["datastream_id"] == "ds-123"
    assert ext["name"] == WEBSDK_EXTENSION_NAME
    assert ext["mock"] is True


def test_mock_data_element_and_rule_and_publish():
    client = MockTagsClient(property_id="PRfixed")
    de = _run(client.create_xdm_data_element("PRfixed", "web.webPageDetails.name", "xdm.path"))
    assert de["data_element_id"].startswith("DE")
    rule = _run(client.create_websdk_rule("PRfixed", "Page View", [de["data_element_id"]]))
    assert rule["rule_id"].startswith("RL")
    assert rule["data_element_refs"] == [de["data_element_id"]]
    pub = _run(client.build_and_publish("PRfixed", "staging"))
    assert pub["library_id"].startswith("LB")
    assert pub["status"] == "succeeded"
    assert pub["environment"] == "staging"
    assert pub["mock"] is True


def test_mock_ids_are_deterministic():
    a = _run(MockTagsClient().ensure_property("Acme", "a.com"))
    b = _run(MockTagsClient().ensure_property("Acme", "a.com"))
    assert a["property_id"] == b["property_id"]


def test_mock_property_id_override():
    prop = _run(MockTagsClient(property_id="PR999").ensure_property("X", "x.com"))
    assert prop["property_id"] == "PR999"


# --------------------------------------------------------------------------- #
# RealTagsClient — delegation + NotImplemented boundaries
# --------------------------------------------------------------------------- #
def _real(service):
    return RealTagsClient(service, "tok", _CREDS)


def test_real_is_not_mock():
    assert _real(AsyncMock()).is_mock is False
    assert _real(AsyncMock()).mode == "live"


def test_real_ensure_property_delegates_to_create_property():
    service = AsyncMock()
    service.create_property.return_value = {"data": {"id": "PR123"}}
    res = _run(_real(service).ensure_property("Acme", "acme.com"))
    assert res["property_id"] == "PR123"
    service.create_property.assert_awaited_once_with("tok", _CREDS, "Acme", "acme.com")


def test_real_install_websdk_extension_delegates():
    service = AsyncMock()
    service.install_websdk_extension.return_value = {"extension_id": "EX1", "property_id": "PR1"}
    res = _run(_real(service).install_websdk_extension("PR1", "ds-1"))
    assert res == {"extension_id": "EX1", "property_id": "PR1"}
    service.install_websdk_extension.assert_awaited_once_with("tok", _CREDS, "PR1", "ds-1")


def test_real_install_captures_extension_id_for_later_steps():
    service = AsyncMock()
    service.install_websdk_extension.return_value = {"extension_id": "EXcaptured"}
    client = _real(service)
    _run(client.install_websdk_extension("PR1", "ds"))
    assert client._extension_id == "EXcaptured"


def test_real_xdm_data_element_delegates_with_extension_id():
    service = AsyncMock()
    service.create_xdm_data_element.return_value = {"data_element_id": "DE1"}
    client = _real(service)
    client._extension_id = "EXalloy"  # captured from install
    res = _run(client.create_xdm_data_element("PR1", "Form XDM", "xdm.form"))
    assert res == {"data_element_id": "DE1"}
    # event_type + correlation_id/tenant + web.webInteraction type/name thread through as trailing
    # args (all default ""); schema binding threads as kwargs (required live — Reactor 409s an
    # empty schema block).
    service.create_xdm_data_element.assert_awaited_once_with(
        "tok", _CREDS, "PR1", "EXalloy", "Form XDM", "xdm.form", "", "", "", "", "",
        schema_id="", schema_version="1.0", sandbox_name="",
    )


def test_real_websdk_rule_delegates_with_extension_id():
    service = AsyncMock()
    service.create_websdk_rule.return_value = {"rule_id": "RL1"}
    client = _real(service)
    client._extension_id = "EXalloy"
    res = _run(client.create_websdk_rule("PR1", "Form Rule", ["DE1"]))
    assert res == {"rule_id": "RL1"}
    # B1: the trigger ("click" by default) is passed through to the service; Phase 3 adds
    # the per-element selector (empty = grouped rule, the default); item 4 adds the
    # custom-code condition source (empty = no doorman, the default).
    service.create_websdk_rule.assert_awaited_once_with(
        "tok", _CREDS, "PR1", "EXalloy", "Form Rule", ["DE1"], "click",
        element_selector="",
        condition_source="",
    )


def test_real_delete_resources_delegates_per_id():
    service = AsyncMock()
    service.delete_launch_resource.return_value = True
    client = _real(service)
    res = _run(client.delete_resources("PR1", {"rules": ["RL1"], "data_elements": ["DE1", "DE2"]}))
    assert res["deleted"]["rules"] == ["RL1"]
    assert res["deleted"]["data_elements"] == ["DE1", "DE2"]
    assert res["errors"] == []
    assert service.delete_launch_resource.await_count == 3


def test_real_build_and_publish_delegates():
    service = AsyncMock()
    service.build_and_publish_websdk.return_value = {"library_id": "LB1", "status": "succeeded"}
    res = _run(_real(service).build_and_publish(
        "PR1", "staging",
        environment_id="ENdev",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
    ))
    assert res == {"library_id": "LB1", "status": "succeeded"}
    service.build_and_publish_websdk.assert_awaited_once_with(
        "tok", _CREDS, "PR1", "staging",
        library_name=None,
        environment_id="ENdev",
        resource_ids={"rules": ["RL1"], "data_elements": ["DE1"]},
        library_id="",
        remove_resource_ids=None,
        remove_revision_rows=None,
        remove_rows_by_origin=None,
    )


# --------------------------------------------------------------------------- #
# Contract + factory
# --------------------------------------------------------------------------- #
def test_both_implementations_are_complete():
    assert issubclass(MockTagsClient, TagsClient)
    assert issubclass(RealTagsClient, TagsClient)
    assert MockTagsClient.__abstractmethods__ == frozenset()
    assert RealTagsClient.__abstractmethods__ == frozenset()


def test_factory_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("TAGS_MODE", raising=False)
    assert isinstance(get_tags_client(), MockTagsClient)


def test_factory_live_is_explicit():
    assert isinstance(get_tags_client(mode="live", service=object(), access_token="t"), RealTagsClient)


def test_factory_unknown_mode_is_mock():
    assert isinstance(get_tags_client(mode="banana"), MockTagsClient)


def test_factory_reads_env(monkeypatch):
    monkeypatch.setenv("TAGS_MODE", "live")
    assert isinstance(get_tags_client(mode=None, service=object(), access_token="t"), RealTagsClient)
    monkeypatch.setenv("TAGS_MODE", "mock")
    assert isinstance(get_tags_client(mode=None), MockTagsClient)

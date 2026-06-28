"""Tests for goal-driven Web SDK rules + XDM data elements (WBS 2.2).

Unit: pure payload/parse builders. Mock-integration: AutotagService.create_xdm_data_element
and create_websdk_rule (rule + alloy send-event component) via a mocked Reactor transport.
NO live Reactor write is fired.
"""

import asyncio
import json

import pytest
from fastapi import HTTPException

from services.websdk_rules import (
    SEND_EVENT_DELEGATE,
    XDM_DATA_ELEMENT_DELEGATE,
    build_send_event_component_payload,
    build_websdk_rule_payload,
    build_xdm_data_element_payload,
    extract_data_element_id,
    extract_rule_component_id,
    extract_rule_id,
)


# --------------------------------------------------------------------------- #
# Pure builders
# --------------------------------------------------------------------------- #
def test_xdm_data_element_payload():
    payload = build_xdm_data_element_payload("Form XDM", "EXalloy", "xdm.form")
    data = payload["data"]
    assert data["type"] == "data_elements"
    assert data["attributes"]["delegate_descriptor_id"] == XDM_DATA_ELEMENT_DELEGATE
    assert "xdm.form" in data["attributes"]["settings"]
    assert data["relationships"]["extension"]["data"]["id"] == "EXalloy"


def test_websdk_rule_payload():
    payload = build_websdk_rule_payload("Form Rule")
    assert payload["data"]["type"] == "rules"
    assert payload["data"]["attributes"]["name"] == "Form Rule"


def test_send_event_component_payload_binds_rule_extension_and_xdm():
    payload = build_send_event_component_payload("RL1", "EXalloy", "Send Event", "DE1")
    data = payload["data"]
    assert data["type"] == "rule_components"
    assert data["attributes"]["delegate_descriptor_id"] == SEND_EVENT_DELEGATE
    assert json.loads(data["attributes"]["settings"])["xdm"] == "%DE1%"
    assert data["relationships"]["extension"]["data"]["id"] == "EXalloy"
    assert data["relationships"]["rules"]["data"][0]["id"] == "RL1"


@pytest.mark.parametrize("extractor", [extract_data_element_id, extract_rule_id, extract_rule_component_id])
def test_extractors(extractor):
    assert extractor({"data": {"id": "X1"}}) == "X1"
    assert extractor({"data": [{"id": "X2"}]}) == "X2"
    assert extractor({"id": "X3"}) == "X3"
    assert extractor({}) == ""
    assert extractor("nope") == ""


# --------------------------------------------------------------------------- #
# Mock-integration
# --------------------------------------------------------------------------- #
def _service():
    from autotag_main import AutotagService

    return AutotagService()


def test_create_xdm_data_element_success(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/data_elements": (201, {"data": {"id": "DE9"}})})
    res = asyncio.run(
        _service().create_xdm_data_element("tok", aep_credentials, "PR1", "EXalloy", "Form XDM", "xdm.form")
    )
    assert res["data_element_id"] == "DE9"
    assert res["name"] == "Form XDM"


def test_create_xdm_data_element_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/data_elements": (400, {"error": "bad"})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _service().create_xdm_data_element("tok", aep_credentials, "PR1", "EXalloy", "Form XDM", "xdm.form")
        )
    assert exc.value.status_code == 400


def test_create_websdk_rule_success(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "/rule_components": (201, {"data": {"id": "RC9"}}),
        "/rules": (201, {"data": {"id": "RL9"}}),
    })
    res = asyncio.run(
        _service().create_websdk_rule("tok", aep_credentials, "PR1", "EXalloy", "Form Rule", ["DE9"])
    )
    assert res["rule_id"] == "RL9"
    assert res["component_id"] == "RC9"
    assert res["name"] == "Form Rule"


def test_create_websdk_rule_rule_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/rules": (500, {"error": "boom"})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _service().create_websdk_rule("tok", aep_credentials, "PR1", "EXalloy", "Form Rule", ["DE9"])
        )
    assert exc.value.status_code == 500


def test_create_websdk_rule_component_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "/rule_components": (500, {"error": "boom"}),
        "/rules": (201, {"data": {"id": "RL9"}}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _service().create_websdk_rule("tok", aep_credentials, "PR1", "EXalloy", "Form Rule", ["DE9"])
        )
    assert exc.value.status_code == 500

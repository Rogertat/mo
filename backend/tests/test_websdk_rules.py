"""Tests for goal-driven Web SDK rules + XDM data elements (WBS 2.2).

Unit: pure payload/parse builders. Mock-integration: AutotagService.create_xdm_data_element
and create_websdk_rule (rule + alloy send-event component) via a mocked Reactor transport.
NO live Reactor write is fired.
"""

import asyncio
import json

import pytest
from fastapi import HTTPException

from core.platform.aep_websdk.rules import (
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
    # NESTED data map (live-sample shape) — a dotted flat key would be sent as a literal field.
    data_map = json.loads(data["attributes"]["settings"])["data"]
    assert data_map == {"xdm": {"form": "%event%"}}
    assert data["relationships"]["extension"]["data"]["id"] == "EXalloy"


def test_xdm_data_element_payload_stamps_event_type():
    # event_type writes the XDM root `eventType` field so AEP can CLASSIFY the event, not just
    # receive the interaction value at xdm_path.
    payload = build_xdm_data_element_payload(
        "Click XDM", "EXalloy", "web.webInteraction.linkClicks", "web.webinteraction.linkClicks"
    )
    data_map = json.loads(payload["data"]["attributes"]["settings"])["data"]
    assert data_map["eventType"] == "web.webinteraction.linkClicks"
    assert data_map["web"]["webInteraction"]["linkClicks"] == "%event%"


def test_xdm_data_element_payload_omits_empty_event_type():
    # No event_type (e.g. the from-scratch setup path) -> no eventType key, behaviour unchanged.
    payload = build_xdm_data_element_payload("Form XDM", "EXalloy", "xdm.form")
    data_map = json.loads(payload["data"]["attributes"]["settings"])["data"]
    assert "eventType" not in data_map


def test_xdm_data_element_payload_stamps_web_interaction_type_and_name():
    # Non-click interactions (e.g. hover) carry web.webInteraction.type="other" + a descriptive
    # name so they stay DISTINCT from real clicks in reporting -- the XDM analog of Adobe's pe=o.
    # type/name MERGE into the same nested web.webInteraction object as the xdm_path value.
    payload = build_xdm_data_element_payload(
        "Hover XDM", "EXalloy", "web.webInteraction.linkClicks", "web.webinteraction.hover",
        web_interaction_type="other", web_interaction_name="Hover interaction",
    )
    data_map = json.loads(payload["data"]["attributes"]["settings"])["data"]
    assert data_map["eventType"] == "web.webinteraction.hover"
    wi = data_map["web"]["webInteraction"]
    assert wi["type"] == "other"
    assert wi["name"] == "Hover interaction"
    assert wi["linkClicks"] == "%event%"  # nested merge did not clobber the xdm_path value


def test_xdm_data_element_payload_omits_empty_web_interaction_fields():
    # Clicks don't pass these -> keys absent -> click recipe payload unchanged.
    payload = build_xdm_data_element_payload(
        "Click XDM", "EXalloy", "web.webInteraction.linkClicks", "web.webinteraction.linkClicks"
    )
    data_map = json.loads(payload["data"]["attributes"]["settings"])["data"]
    wi = data_map["web"]["webInteraction"]
    assert "type" not in wi
    assert "name" not in wi


def test_xdm_data_element_payload_schema_and_sandbox_optional():
    # Default: empty schema, no sandbox block (pre-live behaviour). With schema_id/sandbox_name:
    # the live-sample schema reference shape {"id": ..., "version": "1.0"} + sandbox block.
    plain = json.loads(
        build_xdm_data_element_payload("DE", "EX", "x")["data"]["attributes"]["settings"]
    )
    assert plain["schema"] == {}
    assert "sandbox" not in plain

    bound = json.loads(
        build_xdm_data_element_payload(
            "DE", "EX", "x",
            schema_id="https://ns.adobe.com/aeppsemea/schemas/d1ecd7a9", sandbox_name="prod",
        )["data"]["attributes"]["settings"]
    )
    assert bound["schema"] == {"id": "https://ns.adobe.com/aeppsemea/schemas/d1ecd7a9", "version": "1.0"}
    assert bound["sandbox"] == {"name": "prod"}


def test_websdk_rule_payload():
    payload = build_websdk_rule_payload("Form Rule")
    assert payload["data"]["type"] == "rules"
    assert payload["data"]["attributes"]["name"] == "Form Rule"


def test_send_event_component_payload_binds_rule_extension_and_xdm():
    # Live-sample settings shape: {"xdm":"%<data element NAME>%","instanceName":"alloy"}.
    payload = build_send_event_component_payload("RL1", "EXalloy", "Send Event", "Click XDM")
    data = payload["data"]
    assert data["type"] == "rule_components"
    assert data["attributes"]["delegate_descriptor_id"] == SEND_EVENT_DELEGATE
    settings = json.loads(data["attributes"]["settings"])
    assert settings["xdm"] == "%Click XDM%"
    assert settings["instanceName"] == "alloy"
    assert data["relationships"]["extension"]["data"]["id"] == "EXalloy"
    assert data["relationships"]["rules"]["data"][0]["id"] == "RL1"


def test_send_event_component_payload_instance_name_override_and_no_ref():
    # instanceName follows the property's alloy extension settings; always present, even when
    # no data element ref was resolved (the action still needs an SDK instance to run on).
    custom = build_send_event_component_payload("RL1", "EX", "SE", "DE Name", instance_name="alloy2")
    assert json.loads(custom["data"]["attributes"]["settings"])["instanceName"] == "alloy2"

    bare = json.loads(
        build_send_event_component_payload("RL1", "EX", "SE")["data"]["attributes"]["settings"]
    )
    assert bare == {"instanceName": "alloy"}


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
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


def test_create_xdm_data_element_success(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/data_elements": (201, {"data": {"id": "DE9"}})})
    res = asyncio.run(
        _service().create_xdm_data_element("tok", aep_credentials, "PR1", "EXalloy", "Form XDM", "xdm.form")
    )
    assert res["data_element_id"] == "DE9"
    assert res["name"] == "Form XDM"


def test_create_xdm_data_element_posts_event_type_to_wire(adobe_http_mock, aep_credentials):
    # End-to-end proof: the REAL service path threads event_type into the POSTed data-element body
    # (not just records it as metadata).
    import httpx

    captured = {}

    def handler(request):
        if "/data_elements" in str(request.url):
            captured["body"] = json.loads(request.content.decode() or "{}")
            return httpx.Response(201, json={"data": {"id": "DE9"}})
        return httpx.Response(404, json={})

    adobe_http_mock(handler)
    res = asyncio.run(
        _service().create_xdm_data_element(
            "tok", aep_credentials, "PR1", "EXalloy",
            "Click XDM", "web.webInteraction.linkClicks", "web.webinteraction.linkClicks",
        )
    )
    assert res["event_type"] == "web.webinteraction.linkClicks"
    settings = json.loads(captured["body"]["data"]["attributes"]["settings"])
    assert settings["data"]["eventType"] == "web.webinteraction.linkClicks"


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

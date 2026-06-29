"""Unit tests for the Web SDK rule trigger/event component builders (B1).

These make a Web SDK send-event rule actually fire (e.g. on click) — without a trigger the
rule does nothing live.
"""
import json

from services.websdk_rules import (
    build_rule_event_component_payload,
    default_event_settings,
    event_delegate_for_trigger,
)


def test_event_delegate_for_trigger_click():
    assert event_delegate_for_trigger("click") == "core::events::click"


def test_event_delegate_for_trigger_defaults_to_click():
    assert event_delegate_for_trigger("nonsense") == "core::events::click"
    assert event_delegate_for_trigger("") == "core::events::click"


def test_click_event_settings_have_element_selector():
    settings = default_event_settings("click")
    assert settings.get("elementSelector")
    # page-load events don't need an element selector
    assert default_event_settings("pageload") == {}


def test_build_rule_event_component_payload_shape():
    payload = build_rule_event_component_payload(
        "RL1", "EXcore", "Click trigger", "core::events::click", {"elementSelector": "a"}
    )
    data = payload["data"]
    assert data["type"] == "rule_components"
    assert data["attributes"]["delegate_descriptor_id"] == "core::events::click"
    assert data["attributes"]["order"] == 0
    # bound to the rule + the (Core) extension that owns the event
    assert data["relationships"]["rules"]["data"][0]["id"] == "RL1"
    assert data["relationships"]["extension"]["data"]["id"] == "EXcore"
    settings = json.loads(data["attributes"]["settings"])
    assert settings["elementSelector"] == "a"


def test_event_delegate_for_submit_and_scroll():
    assert event_delegate_for_trigger("submit") == "core::events::submit"
    assert event_delegate_for_trigger("scroll") == "core::events::entersViewport"


def test_submit_event_settings_target_form():
    assert default_event_settings("submit") == {"elementSelector": "form"}


def test_event_delegate_for_mouseover_is_hover():
    assert event_delegate_for_trigger("mouseover") == "core::events::hover"

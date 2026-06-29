"""Goal-driven Web SDK rules + XDM data elements via Reactor (WBS 2.2).

Builds the **new** alloy rule/action type — a Web SDK "send event" action with an
XDM payload — distinct from the Analytics ``/b/ss/`` beacon rules. Pure payload/parse
helpers here are unit-tested; the HTTP calls live in
``AutotagService.create_xdm_data_element`` / ``create_websdk_rule`` and run through a
mocked Reactor transport. ``RealTagsClient`` delegates to them (using the alloy
extension id captured from the install step).

NOTE: the alloy data-element/send-event field shapes are built to the documented
spec but **not yet validated live** (no test property). Pure helpers fix the
structure; field mappings are best-effort and flagged for live validation.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

XDM_DATA_ELEMENT_DELEGATE = "adobe-alloy::dataElements::xdm-object"
SEND_EVENT_DELEGATE = "adobe-alloy::actions::send-event"


def build_xdm_data_element_payload(name: str, extension_id: str, xdm_path: str) -> Dict[str, Any]:
    """POST body for an alloy XDM-object data element on ``/properties/{id}/data_elements``."""
    settings = json.dumps({"schema": {}, "data": {str(xdm_path or ""): "%event%"}})
    return {
        "data": {
            "type": "data_elements",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": XDM_DATA_ELEMENT_DELEGATE,
                "settings": settings,
            },
            "relationships": {
                "extension": {"data": {"id": extension_id, "type": "extensions"}},
            },
        }
    }


def build_websdk_rule_payload(name: str) -> Dict[str, Any]:
    """POST body for the rule shell on ``/properties/{id}/rules``."""
    return {"data": {"type": "rules", "attributes": {"name": name}}}


def build_send_event_component_payload(
    rule_id: str, extension_id: str, name: str, data_element_ref: str = ""
) -> Dict[str, Any]:
    """POST body for the alloy send-event action component, bound to the rule + XDM data element."""
    settings = json.dumps({"xdm": f"%{data_element_ref}%"} if data_element_ref else {})
    return {
        "data": {
            "type": "rule_components",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": SEND_EVENT_DELEGATE,
                "settings": settings,
                "order": 50,
            },
            "relationships": {
                "extension": {"data": {"id": extension_id, "type": "extensions"}},
                "rules": {"data": [{"id": rule_id, "type": "rules"}]},
            },
        }
    }


def _extract_id(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    data = body.get("data")
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id"):
        return str(data[0]["id"])
    if body.get("id"):
        return str(body["id"])
    return ""


def extract_data_element_id(body: Any) -> str:
    return _extract_id(body)


def extract_rule_id(body: Any) -> str:
    return _extract_id(body)


def extract_rule_component_id(body: Any) -> str:
    return _extract_id(body)


# --------------------------------------------------------------------------- #
# Rule trigger (event) components (B1)
# --------------------------------------------------------------------------- #
# The send-event ACTION above does nothing until an EVENT (trigger) fires the rule.
# Web SDK rules trigger off the **Core** extension's events (click / page load). Delegate
# ids + selectors are built to Adobe's documented spec but are **not yet live-validated**
# (no test property), like the rest of this module.
CORE_CLICK_EVENT_DELEGATE = "core::events::click"
CORE_PAGE_LOAD_EVENT_DELEGATE = "core::events::windowLoaded"
CORE_SUBMIT_EVENT_DELEGATE = "core::events::submit"
CORE_ENTERS_VIEWPORT_EVENT_DELEGATE = "core::events::entersViewport"
CORE_HOVER_EVENT_DELEGATE = "core::events::hover"

# Trigger -> Core extension event delegate. click / submit / window-loaded / enters-viewport /
# hover are confirmed Core events. Scroll depth has no native Core event, so it maps to
# enters-viewport (fire when a near-bottom element scrolls into view); an unknown trigger (e.g.
# "focus") falls back to click. Delegate ids are best-effort to Adobe's spec, NOT yet live-validated.
TRIGGER_EVENT_DELEGATES = {
    "click": CORE_CLICK_EVENT_DELEGATE,
    "pageload": CORE_PAGE_LOAD_EVENT_DELEGATE,
    "submit": CORE_SUBMIT_EVENT_DELEGATE,
    "scroll": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "mouseover": CORE_HOVER_EVENT_DELEGATE,
}


def event_delegate_for_trigger(trigger: str) -> str:
    """Map a recipe trigger to a Core event delegate id (default: click)."""
    return TRIGGER_EVENT_DELEGATES.get(str(trigger or "").strip().lower(), CORE_CLICK_EVENT_DELEGATE)


def default_event_settings(trigger: str) -> Dict[str, Any]:
    """Default Core event settings for a trigger. Click/submit need an element selector; scroll
    (enters-viewport) targets a near-bottom sentinel. Best-effort to spec, not live-validated."""
    t = str(trigger or "").strip().lower()
    if t == "click":
        return {
            "elementSelector": 'a, button, [role="button"], input[type="submit"], input[type="button"]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "submit":
        return {"elementSelector": "form"}
    if t == "scroll":
        # enters-viewport: fire when a near-bottom element scrolls into view.
        return {"elementSelector": "footer, .footer, [data-scroll-sentinel]", "frequency": "firstEntry"}
    if t == "mouseover":
        return {"elementSelector": 'a, button, [role="button"]', "delay": 0}
    return {}


def build_rule_event_component_payload(
    rule_id: str,
    extension_id: str,
    name: str,
    delegate_descriptor_id: str,
    settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """POST body for an EVENT (trigger) rule component, bound to the Core extension + the rule.

    This is what actually makes a Web SDK send-event rule *fire* (e.g. on a click). ``order`` is
    0 so the trigger evaluates before the send-event action.
    """
    return {
        "data": {
            "type": "rule_components",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": delegate_descriptor_id,
                "settings": json.dumps(settings or {}),
                "order": 0,
            },
            "relationships": {
                "extension": {"data": {"id": extension_id, "type": "extensions"}},
                "rules": {"data": [{"id": rule_id, "type": "rules"}]},
            },
        }
    }

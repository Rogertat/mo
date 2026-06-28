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

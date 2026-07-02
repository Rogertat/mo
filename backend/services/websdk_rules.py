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

# Tenant-namespaced XDM leaf the heal stamps so the runtime proof can match its correlation id
# (xdm._{tenant}.healCorrelationId). Mirrors aep_heal_runtime_proof.CORRELATION_FIELD.
HEAL_CORRELATION_FIELD = "healCorrelationId"


def build_xdm_data_element_payload(
    name: str,
    extension_id: str,
    xdm_path: str,
    event_type: str = "",
    correlation_id: str = "",
    tenant: str = "",
    web_interaction_type: str = "",
    web_interaction_name: str = "",
) -> Dict[str, Any]:
    """POST body for an alloy XDM-object data element on ``/properties/{id}/data_elements``.

    The ``data`` map sets the captured value at ``xdm_path`` and — when ``event_type`` is given —
    stamps the XDM root ``eventType`` field, so AEP can *classify* the event (not just receive the
    interaction value). ``eventType`` is a standard XDM root field; the shape is best-effort to
    Adobe's spec and confirmed at live validation, like the rest of this module.

    ``web_interaction_type`` / ``web_interaction_name`` (optional) stamp the standard
    ``web.webInteraction.type`` (enum ``other``/``download``/``exit``) and ``web.webInteraction.name``
    fields — used to keep non-click interactions (e.g. hover) DISTINCT from real clicks in reporting,
    the XDM analog of Adobe Analytics' ``pe=o`` "other" link. Both are standard Web-Details fields
    (no schema change needed). Default ``""`` adds nothing (payload unchanged).

    When ``correlation_id`` is supplied (with a ``tenant``), a heal-correlation leaf is added at
    ``_{tenant}.healCorrelationId`` (the XDM tenant namespace) so a runtime proof can confirm THIS
    healed rule fired — not a legacy one. Default ``""`` adds nothing (payload unchanged).
    """
    data: Dict[str, Any] = {str(xdm_path or ""): "%event%"}
    if event_type:
        data["eventType"] = str(event_type)
    if web_interaction_type:
        data["web.webInteraction.type"] = str(web_interaction_type)
    if web_interaction_name:
        data["web.webInteraction.name"] = str(web_interaction_name)
    if correlation_id:
        ns = "_" + str(tenant or "").lstrip("_")
        if ns != "_":  # need a real tenant namespace to be schema-valid
            data[f"{ns}.{HEAL_CORRELATION_FIELD}"] = str(correlation_id)
    settings = json.dumps({"schema": {}, "data": data})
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
CORE_CHANGE_EVENT_DELEGATE = "core::events::change"

# Trigger -> Core extension event delegate. click / submit / window-loaded / enters-viewport /
# hover are confirmed Core events. Scroll depth has no native Core event, so it maps to
# enters-viewport (fire when a near-bottom element scrolls into view). Core also has NO native
# "focus" event, so "focus" (form-start) maps to a Core CLICK scoped to form fields — the closest
# native approximation of "user started the form". Likewise "dropdown" and "location" have no
# distinct Core event — they are clicks on specific controls, so they map to a Core CLICK scoped to
# the exact controls dropdown_probe / location_probe detect (so the deployed rule actually fires on
# them, not just resolves to a recipe). Delegate ids are best-effort to Adobe's spec, NOT yet
# live-validated.
TRIGGER_EVENT_DELEGATES = {
    "click": CORE_CLICK_EVENT_DELEGATE,
    "pageload": CORE_PAGE_LOAD_EVENT_DELEGATE,
    "submit": CORE_SUBMIT_EVENT_DELEGATE,
    "scroll": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "mouseover": CORE_HOVER_EVENT_DELEGATE,
    "focus": CORE_CLICK_EVENT_DELEGATE,
    "dropdown": CORE_CLICK_EVENT_DELEGATE,
    "location": CORE_CLICK_EVENT_DELEGATE,
    # Form phases 3-5 (parity with Adobe): native `change` for field-error; `entersViewport` (scoped
    # to a form) for form-load/view; `blur` has NO native Core event, so form-abandon approximates via
    # a scoped click (best-effort, live-validate).
    "change": CORE_CHANGE_EVENT_DELEGATE,
    "formview": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "blur": CORE_CLICK_EVENT_DELEGATE,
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
    if t == "focus":
        # Form-start: Core has no focus event, so fire a click scoped to form fields (first
        # interaction with the form). bubbleFireIfChildFired keeps it to the first field touched.
        return {
            "elementSelector": "form input, form textarea, form select",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": False,
        }
    if t == "dropdown":
        # Dropdown / menu: click-to-open scoped to the SAME controls dropdown_probe detects
        # (services.interaction_probes.dropdown_probe.DROPDOWN_SELECTOR). A native <select> is
        # semantically a "change"; click-to-open is a valid first interaction and the change-trigger
        # refinement is deferred to live validation.
        return {
            "elementSelector": 'select, [role="combobox"], [role="listbox"], [role="menu"], [aria-haspopup], [aria-expanded]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "location":
        # Location / branch-finder: click scoped to the branch/location controls location_probe
        # detects (probe_config.DEFAULT_LOCATION_CONTROLS). Best-effort to the default controls;
        # project-specific location_controls selectors could be threaded in during live validation.
        return {
            "elementSelector": 'a[href*="location" i], a[href*="branch" i], [data-locator], [data-analytics-role="location"], [data-analytics-role="branch-finder"], [aria-label*="location" i], [aria-label*="branch" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "change":
        # Form field-error phase: Core `change` event scoped to form fields (closest native proxy —
        # validation errors typically surface on change/blur). Best-effort, live-validate.
        return {
            "elementSelector": "form input, form textarea, form select",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "formview":
        # Form-load / form-view: fire once when a form scrolls into view (entersViewport scoped to form).
        return {"elementSelector": "form", "frequency": "firstEntry"}
    if t == "blur":
        # Form-abandon: Core has NO blur/beforeunload event, so this is a best-effort placeholder that
        # fires on a scoped form-field click (overlaps form-start). True abandon needs the site's data
        # layer / custom code — flagged for live validation.
        return {
            "elementSelector": "form input, form textarea, form select",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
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

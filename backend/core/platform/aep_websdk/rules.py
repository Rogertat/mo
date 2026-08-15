"""Goal-driven Web SDK rules + XDM data elements via Reactor (WBS 2.2).

Builds the **new** alloy rule/action type — a Web SDK "send event" action with an
XDM payload — distinct from the Analytics ``/b/ss/`` beacon rules. Pure payload/parse
helpers here are unit-tested; the HTTP calls live in
``AutotagService.create_xdm_data_element`` / ``create_websdk_rule`` and run through a
mocked Reactor transport. ``RealTagsClient`` delegates to them (using the alloy
extension id captured from the install step).

NOTE: the alloy data-element/send-event field shapes were originally built to the
documented spec; on 2026-07-04 they were aligned with REAL working rule payloads from
the demo org (``docs/aep-live-rule-samples/`` — Reactor GET responses for 7 form rules):
send-event settings carry ``instanceName`` and reference the data element **by NAME**
(``%Name%`` token), and XDM ``data`` maps are NESTED objects, not dotted flat keys.
Event delegate ids/selectors remain best-effort pending live validation.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


INPUT_TYPE_SEARCH = "input[type=\"search\"]"
LABEL_FORM_INPUT_FORM_TEXTAREA_FORM_SELECT = "form input, form textarea, form select"

XDM_DATA_ELEMENT_DELEGATE = "adobe-alloy::dataElements::xdm-object"
SEND_EVENT_DELEGATE = "adobe-alloy::actions::send-event"
# Custom-code data elements belong to the CORE extension (same package as the custom-code
# event/condition delegates, both live-verified).
CUSTOM_CODE_DATA_ELEMENT_DELEGATE = "core::dataElements::custom-code"

# Shared name-resolver data element for every click-family recipe. %this.@cleanText% resolves
# EMPTY when the click binds to a textless element (live 2026-07-12: the logo anchor's beacon
# carried name='' — the click landed on the image inside it — and the contract's required-name
# presence check failed the row). This custom-code data element climbs to the nearest
# actionable ancestor and derives the name the way alloy's auto-collection does.
CLICK_NAME_DATA_ELEMENT = "AEP Heal - Click Name"
CLICK_NAME_TOKEN = f"%{CLICK_NAME_DATA_ELEMENT}%"

# Scroll-depth milestone name (25% / 50% / 75% / 100%) stamped into web.webInteraction.name.
# The custom-code scroll EVENT sets window.__aepHealScrollPercent immediately before trigger();
# this DE reads it when the send-event rule resolves the XDM object.
SCROLL_PERCENT_DATA_ELEMENT = "AEP Heal - Scroll Percent"
SCROLL_PERCENT_TOKEN = f"%{SCROLL_PERCENT_DATA_ELEMENT}%"

# Internal-search term stamped into web.webInteraction.name (what the visitor typed).
# The searchsubmit custom-code EVENT sets window.__aepHealSearchTerm + trigger({searchTerm})
# immediately before fire; this DE reads it when the send-event rule resolves the XDM object.
SEARCH_TERM_DATA_ELEMENT = "AEP Heal - Search Term"
SEARCH_TERM_TOKEN = f"%{SEARCH_TERM_DATA_ELEMENT}%"


def click_name_resolver_source() -> str:
    """Custom-code DATA ELEMENT source: clicked control name + surrounding metadata.

    For every ``web.webInteraction.linkClicks`` heal, Edge must show more than the bare button
    label when duplicates exist — e.g. ``View Profile | Arun Mehta``, ``Apply Now | Savings``.

    Reads UI copy only (text / aria-label / title / img alt / href leaf / headings /
    data-product) — never form field values. ``event`` is the rule's triggering event when the
    data element resolves inside a rule; outside a rule context it degrades to '' (the contract
    check treats '' as missing, which is the honest verdict when there is no click to attribute).
    """
    return (
        "var clean = function (s) { return String(s || '').replace(/\\s+/g, ' ').trim(); };\n"
        "var titleCaseSlug = function (s) {\n"
        "  return clean(String(s || '').replace(/[-_]+/g, ' '))"
        ".replace(/\\b\\w/g, function (c) { return c.toUpperCase(); });\n"
        "};\n"
        "var ev = typeof event !== 'undefined' ? event : null;\n"
        "var el = ev && (ev.element || (ev.nativeEvent && ev.nativeEvent.target));\n"
        "if (!el) return '';\n"
        "if (el.closest) {\n"
        "  var owner = el.closest('a,button,[role=\"button\"],select,[role=\"tab\"],"
        "[aria-haspopup],[aria-expanded],input');\n"
        "  if (owner) el = owner;\n"
        "}\n"
        "var t = '';\n"
        "if (el.getAttribute) {\n"
        "  t = clean(el.getAttribute('aria-label') || el.getAttribute('title') || '');\n"
        "}\n"
        "if (!t) t = clean(el.textContent || '');\n"
        "if (t.length > 60) t = clean(t.split(/\\n/)[0]).slice(0, 60);\n"
        "if (!t && el.tagName === 'IMG' && el.getAttribute) {\n"
        "  t = clean(el.getAttribute('alt') || '');\n"
        "}\n"
        "if (!t && el.querySelector) {\n"
        "  var img = el.querySelector('img[alt]');\n"
        "  if (img) t = clean(img.getAttribute('alt') || '');\n"
        "}\n"
        "if (!t && el.href) {\n"
        "  try {\n"
        "    var parts = String(el.href).split('#')[0].split('?')[0].split('/');\n"
        "    t = parts.filter(Boolean).pop() || 'link';\n"
        "  } catch (e) { t = 'link'; }\n"
        "}\n"
        # Metadata beside the button label (card title, product, person, nearest heading).
        "var section = '';\n"
        "if (el.getAttribute) {\n"
        "  section = titleCaseSlug(el.getAttribute('data-product') || '');\n"
        "  if (!section) section = titleCaseSlug(el.getAttribute('data-leader-id') || '');\n"
        "}\n"
        "var card = el.closest ? el.closest("
        "'.product-card, .team-card, .card, [data-product], [data-leader-id], "
        "article, [class*=\"card\" i]'"
        ") : null;\n"
        "if (!section && card && card.getAttribute) {\n"
        "  section = titleCaseSlug(card.getAttribute('data-product') || '');\n"
        "  if (!section) section = titleCaseSlug(card.getAttribute('data-leader-id') || '');\n"
        "}\n"
        "if (!section && card && card.querySelector) {\n"
        "  var ch = card.querySelector("
        "'h1,h2,h3,h4,h5,h6,[class*=\"title\" i],[class*=\"name\" i]'"
        ");\n"
        "  if (ch) section = clean(ch.textContent || ch.innerText || '');\n"
        "}\n"
        "if (!section) {\n"
        "  var headingSelector = 'h1,h2,h3,h4,h5,h6';\n"
        "  var cur = el;\n"
        "  while (cur && !section) {\n"
        "    if (cur.querySelector) {\n"
        "      var h = cur.querySelector(headingSelector);\n"
        "      var ht = h ? clean(h.innerText || h.textContent) : '';\n"
        "      if (ht && ht.toLowerCase() !== String(t).toLowerCase()) section = ht;\n"
        "    }\n"
        "    if (!section && cur.parentElement) {\n"
        "      var sib = cur.previousElementSibling;\n"
        "      while (sib && !section) {\n"
        "        if (sib.matches && sib.matches(headingSelector)) {\n"
        "          section = clean(sib.innerText || sib.textContent);\n"
        "        } else if (sib.querySelector) {\n"
        "          var hs = sib.querySelector(headingSelector);\n"
        "          if (hs) section = clean(hs.innerText || hs.textContent);\n"
        "        }\n"
        "        sib = sib.previousElementSibling;\n"
        "      }\n"
        "    }\n"
        "    cur = cur.parentElement;\n"
        "  }\n"
        "}\n"
        "if (section && section.length > 80) section = section.slice(0, 80);\n"
        "if (section && t && section.toLowerCase() !== t.toLowerCase() && "
        "t.toLowerCase().indexOf(section.toLowerCase()) < 0) {\n"
        "  t = t + ' | ' + section;\n"
        "}\n"
        "return String(t).slice(0, 100);"
    )


def scroll_percent_resolver_source() -> str:
    """Custom-code DATA ELEMENT source: the scroll milestone just fired (e.g. ``25%``).

    Prefers ``event.scrollPercent`` when the custom-code EVENT passed it to ``trigger()``,
    otherwise falls back to ``window.__aepHealScrollPercent`` set by the scroll EVENT source
    immediately before ``trigger()``. Empty outside a scroll-rule context."""
    return (
        "var ev = typeof event !== 'undefined' ? event : null;\n"
        "if (ev && ev.scrollPercent != null && String(ev.scrollPercent).trim()) {\n"
        "  return String(ev.scrollPercent).trim();\n"
        "}\n"
        "var w = typeof window !== 'undefined' ? window : null;\n"
        "return (w && w.__aepHealScrollPercent) ? String(w.__aepHealScrollPercent) : '';"
    )


def search_term_resolver_source() -> str:
    """Custom-code DATA ELEMENT source: the search query the visitor just submitted.

    Resolution order:
      1. ``event.searchTerm`` from the searchsubmit custom-code EVENT
      2. ``window.__aepHealSearchTerm`` stamped immediately before ``trigger()``
      3. Value of the triggering input / nearest search field in a submit form
    Truncated to 100 chars; empty outside a search-rule context."""
    return (
        "function clean(v) {\n"
        "  return String(v == null ? '' : v).replace(/\\s+/g, ' ').trim().slice(0, 100);\n"
        "}\n"
        "var ev = typeof event !== 'undefined' ? event : null;\n"
        "if (ev && ev.searchTerm != null && clean(ev.searchTerm)) {\n"
        "  return clean(ev.searchTerm);\n"
        "}\n"
        "var w = typeof window !== 'undefined' ? window : null;\n"
        "if (w && w.__aepHealSearchTerm && clean(w.__aepHealSearchTerm)) {\n"
        "  return clean(w.__aepHealSearchTerm);\n"
        "}\n"
        "var el = ev && (ev.element || (ev.nativeEvent && ev.nativeEvent.target));\n"
        "if (el) {\n"
        "  if (el.value != null && clean(el.value)) return clean(el.value);\n"
        "  var form = el.form || (el.closest && el.closest('form'));\n"
        "  if (form && form.querySelector) {\n"
        "    var input = form.querySelector(\n"
        "      'input[type=\"search\"], input[name=\"q\"], input[name=\"query\"], '\n"
        "      + 'input[name*=\"search\" i], input[placeholder*=\"search\" i], '\n"
        "      + 'input[aria-label*=\"search\" i]'\n"
        "    );\n"
        "    if (input && input.value != null && clean(input.value)) return clean(input.value);\n"
        "  }\n"
        "}\n"
        "return '';"
    )


def build_custom_code_data_element_payload(
    name: str,
    core_extension_id: str,
    source: str,
) -> Dict[str, Any]:
    """POST body for a Core custom-code data element on ``/properties/{id}/data_elements``."""
    return {
        "data": {
            "type": "data_elements",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": CUSTOM_CODE_DATA_ELEMENT_DELEGATE,
                "settings": json.dumps({"source": source}),
            },
            "relationships": {
                "extension": {"data": {"id": core_extension_id, "type": "extensions"}},
            },
        }
    }

# Tenant-namespaced XDM leaf the heal stamps so the runtime proof can match its correlation id
# (xdm._{tenant}.healCorrelationId). Mirrors aep_heal_runtime_proof.CORRELATION_FIELD.
HEAL_CORRELATION_FIELD = "healCorrelationId"


def _assign_xdm_path(target: Dict[str, Any], path: str, value: Any) -> None:
    """Set ``value`` at dotted ``path`` inside ``target`` as NESTED objects.

    Live rule payloads (docs/aep-live-rule-samples/) show XDM ``data`` maps as nested objects
    (``{"web": {"fillOutForm": {...}}, "_aeppsemea": {...}}``). A flat dotted key would be sent
    by alloy as a literal field named e.g. ``"web.webInteraction.type"`` — invalid XDM, and the
    runtime proof's tenant-namespace scan would never find the correlation id.
    """
    parts = [p for p in str(path or "").split(".") if p]
    if not parts:
        return
    node = target
    for part in parts[:-1]:
        nxt = node.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            node[part] = nxt
        node = nxt
    node[parts[-1]] = value


def build_xdm_data_element_payload(
    name: str,
    extension_id: str,
    xdm_path: str,
    event_type: str = "",
    correlation_id: str = "",
    tenant: str = "",
    web_interaction_type: str = "",
    web_interaction_name: str = "",
    schema_id: str = "",
    schema_version: str = "1.0",
    sandbox_name: str = "",
    xdm_value: Any = None,
) -> Dict[str, Any]:
    """POST body for an alloy XDM-object data element on ``/properties/{id}/data_elements``.

    The ``data`` map sets the captured value at ``xdm_path`` (nested, per the live samples) and —
    when ``event_type`` is given — stamps the XDM root ``eventType`` field, so AEP can *classify*
    the event (not just receive the interaction value).

    ``web_interaction_type`` / ``web_interaction_name`` (optional) stamp the standard
    ``web.webInteraction.type`` (enum ``other``/``download``/``exit``) and ``web.webInteraction.name``
    fields — used to keep non-click interactions (e.g. hover) DISTINCT from real clicks in reporting,
    the XDM analog of Adobe Analytics' ``pe=o`` "other" link. Both are standard Web-Details fields
    (no schema change needed). Default ``""`` adds nothing (payload unchanged).

    When ``correlation_id`` is supplied (with a ``tenant``), a heal-correlation leaf is added at
    ``_{tenant}.healCorrelationId`` (the XDM tenant namespace, nested — matching what
    ``aep_heal_runtime_proof`` scans for) so a runtime proof can confirm THIS healed rule fired.

    ``schema_id``/``schema_version`` (optional) bind the data element to a real XDM schema —
    the live samples reference ``{"id": "https://ns.adobe.com/<tenant>/schemas/…", "version": "1.0"}``.
    ``sandbox_name`` (optional) adds the ``sandbox`` block the alloy UI writes. Defaults keep the
    prior empty-schema shape; Phase 6 threads the real ids once live access exists.
    """
    data: Dict[str, Any] = {}
    # Default "%event%" serializes the triggering event object into the slot — fine for
    # presence-checked fields but NOT for XDM measures: linkClicks must be {"value": 1}
    # (live-found 2026-07-12: the CTA-strict verdict failed rule-driven clicks with
    # "linkClicks.value is missing or not 1"). Recipes that target a measure pass an explicit
    # literal via ``xdm_value`` (e.g. path "web.webInteraction.linkClicks.value", value 1).
    _assign_xdm_path(data, xdm_path, "%event%" if xdm_value is None else xdm_value)
    if event_type:
        data["eventType"] = str(event_type)
    if web_interaction_type:
        _assign_xdm_path(data, "web.webInteraction.type", str(web_interaction_type))
    if web_interaction_name:
        _assign_xdm_path(data, "web.webInteraction.name", str(web_interaction_name))
    if correlation_id:
        ns = "_" + str(tenant or "").lstrip("_")
        if ns != "_":  # need a real tenant namespace to be schema-valid
            _assign_xdm_path(data, f"{ns}.{HEAL_CORRELATION_FIELD}", str(correlation_id))
    schema: Dict[str, Any] = (
        {"id": str(schema_id), "version": str(schema_version or "1.0")} if schema_id else {}
    )
    settings_map: Dict[str, Any] = {"schema": schema, "data": data}
    if sandbox_name:
        settings_map["sandbox"] = {"name": str(sandbox_name)}
    settings = json.dumps(settings_map)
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
    rule_id: str, extension_id: str, name: str, data_element_ref: str = "",
    instance_name: str = "alloy",
) -> Dict[str, Any]:
    """POST body for the alloy send-event action component, bound to the rule + XDM data element.

    ``data_element_ref`` must be the data element **NAME** — Launch's ``%…%`` token resolves by
    name, not id (live sample: ``{"xdm":"%XDM Variable%","instanceName":"alloy"}``).
    ``instance_name`` is the alloy SDK instance the action uses; callers should pass the name
    parsed from the property's alloy extension settings (default ``"alloy"``).
    """
    settings_map: Dict[str, Any] = {"instanceName": str(instance_name or "alloy")}
    if data_element_ref:
        settings_map["xdm"] = f"%{data_element_ref}%"
    settings = json.dumps(settings_map)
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
# Core event delegate ids are HYPHENATED, live-verified 2026-07-05 against the demo-org Core
# package (GET /extension_packages/{core}.events[].id): e.g. core::events::window-loaded,
# core::events::enters-viewport. An earlier camelCase form (windowLoaded/entersViewport) 400s
# "does not provide delegate" — it only ever worked for single-word events (click/submit/hover).
CORE_CLICK_EVENT_DELEGATE = "core::events::click"
# Page view fires on LIBRARY-LOADED, not window-loaded. Live evidence 2026-07-06: a
# correctly-built window-loaded page-view rule produced ZERO /ee on load (while interaction
# rules fired fine); the demo property's OWN working Web SDK page-view rule uses
# core::events::library-loaded (Adobe's recommended pattern — fires once the Launch library
# is ready so the alloy send-event runs). Switched to match. window-loaded kept as a constant
# for reference but no longer the page-load default.
CORE_LIBRARY_LOADED_EVENT_DELEGATE = "core::events::library-loaded"
CORE_WINDOW_LOADED_EVENT_DELEGATE = "core::events::window-loaded"
CORE_PAGE_LOAD_EVENT_DELEGATE = CORE_LIBRARY_LOADED_EVENT_DELEGATE
CORE_SUBMIT_EVENT_DELEGATE = "core::events::submit"
CORE_ENTERS_VIEWPORT_EVENT_DELEGATE = "core::events::enters-viewport"
CORE_HOVER_EVENT_DELEGATE = "core::events::hover"
CORE_CHANGE_EVENT_DELEGATE = "core::events::change"
CORE_FOCUS_EVENT_DELEGATE = "core::events::focus"
CORE_CUSTOM_CODE_EVENT_DELEGATE = "core::events::custom-code"

# Trigger -> Core extension event delegate. click / submit / window-loaded / enters-viewport /
# hover are confirmed Core events. Scroll depth has no native Core milestone event, so it maps
# to a custom-code EVENT that fires once per 25/50/75/100% depth (mirrors Adobe Analytics Scroll
# Depth). "focus" (form-start) uses the REAL Core focus event — live-verified 2026-07-05 against
# the demo-org Core package v3.3.0: core::events::focus (and ::blur) EXIST with the same settings
# schema as click (elementSelector, elementProperties, bubble flags); the earlier "Core has no
# focus event" belief was wrong. "dropdown" and "location" have no distinct Core event — they are
# clicks on specific controls, so they map to a Core CLICK scoped to the exact controls
# dropdown_probe / location_probe detect (so the deployed rule actually fires on them, not just
# resolves to a recipe).
TRIGGER_EVENT_DELEGATES = {
    "click": CORE_CLICK_EVENT_DELEGATE,
    "pageload": CORE_PAGE_LOAD_EVENT_DELEGATE,
    "submit": CORE_SUBMIT_EVENT_DELEGATE,
    "scroll": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    # Horizontal product-strip scroll (scrollLeft on .horizontal-scroll-track / #product-scroll).
    "horizontalscroll": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "mouseover": CORE_HOVER_EVENT_DELEGATE,
    "focus": CORE_FOCUS_EVENT_DELEGATE,
    "dropdown": CORE_CLICK_EVENT_DELEGATE,
    "location": CORE_CLICK_EVENT_DELEGATE,
    # Form phases 3-5 (parity with Adobe): native `change` for field-error; `entersViewport` (scoped
    # to a form) for form-load/view. Core DOES have a native blur event (core::events::blur,
    # live-verified 2026-07-05) — switch "blur" to it when form-abandon gets its live-validation
    # round (checklist item 6); mapped to click until then.
    "change": CORE_CHANGE_EVENT_DELEGATE,
    "formview": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "blur": CORE_CLICK_EVENT_DELEGATE,
    # Form-abandon (item 6, 2026-07-05): a custom-code EVENT (live-verified: schema requires
    # "source", wrapped into a function at build time). The source registers per-form
    # listeners — input marks "started", submit marks "submitted", pagehide/beforeunload
    # fires trigger() only when started && !submitted. This replaces the old blur/click
    # approximation, which over-fired on every field exit.
    "formabandon": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    # Standalone search boxes (no wrapping form): Enter in the scoped input fires sendEvent.
    "searchsubmit": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    # statusMessage family (WBS 9.1): message IMPRESSIONS via enters-viewport — covers both
    # static banners scrolled into view and dynamically-inserted ones (Core's poller sees new
    # elements); an insertion-only MutationObserver would miss static banners.
    "errormessage": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "successmessage": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    # Auth family (WBS 9.2): like dropdown/location these are CLICKS on specific controls —
    # the ground truth (Luma, 2026-07-12) is that real logins surface as linkClicks on the
    # submit button, and the auth probe drives a submit-button CLICK with the actual
    # submission suppressed, so a click trigger fires under the probe while a submit trigger
    # would not.
    "login": CORE_CLICK_EVENT_DELEGATE,
    "signup": CORE_CLICK_EVENT_DELEGATE,
    "forgotpassword": CORE_CLICK_EVENT_DELEGATE,
    "sociallogin": CORE_CLICK_EVENT_DELEGATE,
    # fieldChange + siteSearch family (WBS 9.3): filters are clicks on chips/toggles; sort /
    # checkbox / radio / multi-select are native `change` interactions.
    "filterselect": CORE_CLICK_EVENT_DELEGATE,
    "sortselect": CORE_CHANGE_EVENT_DELEGATE,
    "checkboxchange": CORE_CHANGE_EVENT_DELEGATE,
    "radiochange": CORE_CHANGE_EVENT_DELEGATE,
    # linkClicks-reuse core family (WBS 9.4): modal/dialog buttons and carousel controls are
    # clicks; video play is Core's native media delegate (hyphenated id per the live-verified
    # naming pattern — flagged for live validation like enters-viewport was).
    "modalclick": CORE_CLICK_EVENT_DELEGATE,
    "carouselclick": CORE_CLICK_EVENT_DELEGATE,
    "mediaplay": "core::events::media-play",
    # Templated tail (WBS 9.5).
    "tabclick": CORE_CLICK_EVENT_DELEGATE,
    "multiselectchange": CORE_CHANGE_EVENT_DELEGATE,
    "drawerclick": CORE_CLICK_EVENT_DELEGATE,
    "hamburgerclick": CORE_CLICK_EVENT_DELEGATE,
    "menuclick": CORE_CLICK_EVENT_DELEGATE,
    "breadcrumbclick": CORE_CLICK_EVENT_DELEGATE,
    "paginationclick": CORE_CLICK_EVENT_DELEGATE,
    "sidebarclick": CORE_CLICK_EVENT_DELEGATE,
    "anchorclick": CORE_CLICK_EVENT_DELEGATE,
    "gestureswipe": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "gesturedrag": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "gesturepinch": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "gesturepull": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "gesturelongpress": CORE_CUSTOM_CODE_EVENT_DELEGATE,
    "fileupload": CORE_CHANGE_EVENT_DELEGATE,
    "popupimpression": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "overlayimpression": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    # Backlog 13 (2026-07-13). Input entry is a native `change`; the click tail rides the
    # live-proven click delegate on control-scoped selectors; loading/progress are
    # impressions (enters-viewport, like the statusMessage family).
    "textinput": CORE_CHANGE_EVENT_DELEGATE,
    "datechange": CORE_CHANGE_EVENT_DELEGATE,
    "otpchange": CORE_CHANGE_EVENT_DELEGATE,
    "alertpopupclick": CORE_CLICK_EVENT_DELEGATE,
    "popupclick": CORE_CLICK_EVENT_DELEGATE,
    "tooltipclick": CORE_CLICK_EVENT_DELEGATE,
    "imagezoomclick": CORE_CLICK_EVENT_DELEGATE,
    "lightboxclick": CORE_CLICK_EVENT_DELEGATE,
    "galleryclick": CORE_CLICK_EVENT_DELEGATE,
    "toastclick": CORE_CLICK_EVENT_DELEGATE,
    "toastimpression": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "passwordtoggleclick": CORE_CLICK_EVENT_DELEGATE,
    "otpverifyclick": CORE_CLICK_EVENT_DELEGATE,
    "loadingimpression": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
    "progressimpression": CORE_ENTERS_VIEWPORT_EVENT_DELEGATE,
}


def form_abandon_event_source(form_selector: str = "form") -> str:
    """Custom-code EVENT source for honest form-abandon (typed something, never submitted,
    left the page). ``trigger`` is provided by Launch's function wrapper. pagehide AND
    beforeunload both registered (fired once) — pagehide is the reliable modern signal.
    Limits (documented): delivery during unload depends on the browser flushing the beacon;
    a visitor who focused but never typed does not count as "started"."""
    sel = json.dumps(str(form_selector or "form"))
    return (
        "var forms = document.querySelectorAll(" + sel + ");\n"
        "for (var i = 0; i < forms.length; i++) (function (form) {\n"
        "  var started = false, submitted = false, fired = false;\n"
        "  form.addEventListener('input', function () { started = true; }, true);\n"
        "  form.addEventListener('submit', function () { submitted = true; }, true);\n"
        "  var fire = function () {\n"
        "    if (started && !submitted && !fired) { fired = true; trigger(); }\n"
        "  };\n"
        "  // pagehide is the reliable modern signal; beforeunload is a fallback for older\n"
        "  // browsers. The `fired` guard makes them mutually exclusive (one abandon = one\n"
        "  // event) so a browser firing BOTH does not double-count.\n"
        "  window.addEventListener('pagehide', fire, { once: true });\n"
        "  window.addEventListener('beforeunload', fire, { once: true });\n"
        "})(forms[i]);"
    )


def search_submit_event_source(input_selector: str = INPUT_TYPE_SEARCH) -> str:
    """Custom-code EVENT source for standalone search boxes (no wrapping ``<form>``).

    Fires ``trigger()`` when the visitor presses Enter in the scoped search input — the same
    interaction the internal-search probe exercises.

    Uses document-level capture delegation (not ``querySelectorAll`` at rule load) so search
    inputs revealed after a header toggle — Xerabank / Luma pattern — still receive listeners.
    """
    sel = json.dumps(str(input_selector or INPUT_TYPE_SEARCH))
    return (
        "var SELECTOR = " + sel + ";\n"
        "var lastFire = 0;\n"
        "function termFrom(el) {\n"
        "  if (!el) return '';\n"
        "  if (el.value != null && String(el.value).trim()) {\n"
        "    return String(el.value).replace(/\\s+/g, ' ').trim().slice(0, 100);\n"
        "  }\n"
        "  var form = el.form || (el.closest && el.closest('form'));\n"
        "  if (form && form.querySelector) {\n"
        "    try {\n"
        "      var input = form.querySelector(SELECTOR);\n"
        "      if (input && input.value != null) {\n"
        "        return String(input.value).replace(/\\s+/g, ' ').trim().slice(0, 100);\n"
        "      }\n"
        "    } catch (e) {}\n"
        "  }\n"
        "  return '';\n"
        "}\n"
        "function fireSearch(el) {\n"
        "  var now = Date.now ? Date.now() : +new Date();\n"
        "  if (now - lastFire < 250) return;\n"
        "  lastFire = now;\n"
        "  var term = termFrom(el);\n"
        "  window.__aepHealSearchTerm = term;\n"
        "  trigger({ searchTerm: term });\n"
        "}\n"
        "function isSearchInput(el) {\n"
        "  if (!el || el.nodeType !== 1) return false;\n"
        "  try { return el.matches && el.matches(SELECTOR); } catch (e) { return false; }\n"
        "}\n"
        "document.addEventListener('keydown', function (e) {\n"
        "  if (!isSearchInput(e.target)) return;\n"
        "  if (e.key === 'Enter' || e.keyCode === 13) { fireSearch(e.target); }\n"
        "}, true);\n"
        "document.addEventListener('submit', function (e) {\n"
        "  var form = e.target;\n"
        "  if (!form || !form.querySelector) return;\n"
        "  try {\n"
        "    var input = form.querySelector(SELECTOR);\n"
        "    if (input) { fireSearch(input); }\n"
        "  } catch (err) {}\n"
        "}, true);"
    )


def scroll_depth_event_source() -> str:
    """Custom-code EVENT source for scroll-depth milestones (25 / 50 / 75 / 100).

    Fires ``trigger({ scrollPercent: 'N%' })`` once per milestone as the visitor scrolls
    down (rAF-throttled). Short pages that already cover the full height fire 100% once
    on load. Sets ``window.__aepHealScrollPercent`` so the Scroll Percent data element can
    stamp ``web.webInteraction.name`` even if the event detail is not forwarded."""
    return (
        "var milestones = [25, 50, 75, 100];\n"
        "var fired = {};\n"
        "var ticking = false;\n"
        "function depthPct() {\n"
        "  var doc = document.documentElement || {};\n"
        "  var body = document.body || {};\n"
        "  var scrollTop = window.pageYOffset || doc.scrollTop || body.scrollTop || 0;\n"
        "  var view = window.innerHeight || doc.clientHeight || 0;\n"
        "  var height = Math.max(doc.scrollHeight || 0, body.scrollHeight || 0) - view;\n"
        "  if (height <= 0) return 100;\n"
        "  return Math.min(100, Math.round((scrollTop / height) * 100));\n"
        "}\n"
        "function check() {\n"
        "  ticking = false;\n"
        "  var pct = depthPct();\n"
        "  for (var i = 0; i < milestones.length; i++) {\n"
        "    var m = milestones[i];\n"
        "    if (pct >= m && !fired[m]) {\n"
        "      fired[m] = true;\n"
        "      var label = String(m) + '%';\n"
        "      window.__aepHealScrollPercent = label;\n"
        "      trigger({ scrollPercent: label });\n"
        "    }\n"
        "  }\n"
        "}\n"
        "function onScroll() {\n"
        "  if (!ticking) {\n"
        "    ticking = true;\n"
        "    if (window.requestAnimationFrame) window.requestAnimationFrame(check);\n"
        "    else setTimeout(check, 50);\n"
        "  }\n"
        "}\n"
        "window.addEventListener('scroll', onScroll, { passive: true });\n"
        "check();"
    )


def horizontal_scroll_depth_event_source() -> str:
    """Custom-code EVENT source for *horizontal* scroll milestones (25 / 50 / 75 / 100).

    Listens on dedicated horizontal tracks (``.horizontal-scroll-track``, ``#product-scroll``)
    — NOT the window vertical scroll. Fires once per milestone as ``scrollLeft`` advances;
    stamps ``window.__aepHealScrollPercent`` as ``H-25%`` / ``H-50%`` / … so reporting and
    the audit can distinguish from vertical depth (``25%`` / ``50%``).
    """
    return (
        "var SELECTOR = '.horizontal-scroll-track, #product-scroll .horizontal-scroll-track, "
        "#product-scroll, [data-horizontal-scroll]';\n"
        "var milestones = [25, 50, 75, 100];\n"
        "var attached = [];\n"
        "function attach(el) {\n"
        "  if (!el || attached.indexOf(el) >= 0) return;\n"
        "  attached.push(el);\n"
        "  var fired = {};\n"
        "  var ticking = false;\n"
        "  function depthPct() {\n"
        "    var max = (el.scrollWidth || 0) - (el.clientWidth || 0);\n"
        "    if (max <= 0) return 0;\n"
        "    return Math.min(100, Math.round(((el.scrollLeft || 0) / max) * 100));\n"
        "  }\n"
        "  function check() {\n"
        "    ticking = false;\n"
        "    var pct = depthPct();\n"
        "    for (var i = 0; i < milestones.length; i++) {\n"
        "      var m = milestones[i];\n"
        "      if (pct >= m && !fired[m]) {\n"
        "        fired[m] = true;\n"
        "        var label = 'H-' + String(m) + '%';\n"
        "        window.__aepHealScrollPercent = label;\n"
        "        trigger({ scrollPercent: label });\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "  function onScroll() {\n"
        "    if (!ticking) {\n"
        "      ticking = true;\n"
        "      if (window.requestAnimationFrame) window.requestAnimationFrame(check);\n"
        "      else setTimeout(check, 50);\n"
        "    }\n"
        "  }\n"
        "  el.addEventListener('scroll', onScroll, { passive: true });\n"
        "  // Wheel with horizontal intent (trackpads / shift+wheel) also advances scrollLeft\n"
        "  // on overflow-x tracks; listen so milestones still fire when scroll event is muted.\n"
        "  el.addEventListener('wheel', function () { onScroll(); }, { passive: true });\n"
        "  check();\n"
        "}\n"
        "function scan() {\n"
        "  var nodes = document.querySelectorAll(SELECTOR);\n"
        "  for (var i = 0; i < nodes.length; i++) {\n"
        "    var n = nodes[i];\n"
        "    attach(n);\n"
        "    if (n && n.querySelectorAll) {\n"
        "      var kids = n.querySelectorAll('.horizontal-scroll-track');\n"
        "      for (var j = 0; j < kids.length; j++) attach(kids[j]);\n"
        "    }\n"
        "  }\n"
        "}\n"
        "scan();\n"
        "if (window.MutationObserver) {\n"
        "  try {\n"
        "    new MutationObserver(function () { scan(); }).observe(\n"
        "      document.documentElement || document.body,\n"
        "      { childList: true, subtree: true }\n"
        "    );\n"
        "  } catch (e) {}\n"
        "}\n"
        "setTimeout(scan, 500);\n"
        "setTimeout(scan, 2000);\n"
        "setTimeout(scan, 5000);"
    )


# Selectors aligned with gesture_probe / navigation_probe (keep heal rules in sync with audit).
_GESTURE_SWIPE_SELECTOR = (
    ".swiper, .slick-slider, [class*='carousel'], "
    "[class*='gallery'][class*='swipe'], [data-swipe]"
)
_GESTURE_DRAG_SELECTOR = (
    "[draggable='true'], [class*='sortable'] [class*='handle'], "
    "[class*='drag-handle'], [data-draggable]"
)
_GESTURE_PINCH_SELECTOR = (
    "[class*='pinch'], [class*='map'] canvas, .leaflet-container, "
    "[class*='image-viewer'], [data-pinch-zoom]"
)
_GESTURE_PULL_SELECTOR = (
    "[class*='pull-to-refresh'], [data-pull-refresh], "
    "[class*='ptr'], main[class*='scroll']"
)
_GESTURE_LONG_PRESS_SELECTOR = (
    "[data-long-press], [class*='long-press'], "
    "[class*='context-menu'], [oncontextmenu]"
)


def _gesture_match_helper_js() -> str:
    return (
        "function match(el) {\n"
        "  while (el && el.nodeType === 1) {\n"
        "    try { if (el.matches && el.matches(SELECTOR)) return el; } catch (e) {}\n"
        "    el = el.parentElement;\n"
        "  }\n"
        "  return null;\n"
        "}\n"
    )


def gesture_swipe_event_source(
    selector: str = _GESTURE_SWIPE_SELECTOR,
    *,
    debounce_key: str = "aep",
) -> str:
    """Custom-code EVENT: horizontal swipe on carousel/swipe surfaces (gesture_probe parity).

    Fires on a real swipe (touch or pointer drag ≥ 40px), not on a click of the
    carousel next/prev controls. Debounced per platform so AEP/Launch/GTM on the
    same page do not swallow each other's beacons.
    """
    sel = json.dumps(str(selector or _GESTURE_SWIPE_SELECTOR))
    ns = json.dumps(str(debounce_key or "aep").strip() or "aep")
    return (
        "var SELECTOR = " + sel + ";\n"
        "var DEBOUNCE_NS = " + ns + ";\n"
        "var startX = 0, startY = 0, tracking = false, startEl = null;\n"
        + _gesture_match_helper_js()
        + "function isControl(el){\n"
        "  while (el && el.nodeType === 1) {\n"
        "    try {\n"
        "      if (el.matches && el.matches("
        "'.swiper-button-next, .swiper-button-prev, .slick-arrow, "
        "[class*=\"carousel-control\"], [class*=\"carousel-nav\"], "
        "button[aria-label*=\"next\" i], button[aria-label*=\"prev\" i], "
        "button[aria-label*=\"previous\" i]'"
        ")) return true;\n"
        "    } catch (e) {}\n"
        "    el = el.parentElement;\n"
        "  }\n"
        "  return false;\n"
        "}\n"
        "function fire(){\n"
        "  var now = Date.now();\n"
        "  var store = window.__aaSwipeHealLastFireByNs = window.__aaSwipeHealLastFireByNs || {};\n"
        "  var prev = store[DEBOUNCE_NS] || 0;\n"
        "  if (now - prev < 400) return;\n"
        "  store[DEBOUNCE_NS] = now;\n"
        "  trigger();\n"
        "}\n"
        "function begin(x, y, el){ startX = x; startY = y; tracking = true; startEl = el || null; }\n"
        "function finish(x, y, target){\n"
        "  if (!tracking) return;\n"
        "  tracking = false;\n"
        "  var el = startEl || target;\n"
        "  startEl = null;\n"
        "  if (isControl(target) || isControl(el)) return;\n"
        "  if (!match(el) && !match(target)) return;\n"
        "  var dx = x - startX, dy = y - startY;\n"
        "  if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) { fire(); }\n"
        "}\n"
        "document.addEventListener('touchstart', function (e) {\n"
        "  var hit = match(e.target);\n"
        "  if (!hit) return;\n"
        "  var t = e.changedTouches && e.changedTouches[0];\n"
        "  if (!t) return;\n"
        "  begin(t.clientX, t.clientY, hit);\n"
        "}, true);\n"
        "document.addEventListener('touchend', function (e) {\n"
        "  var t = e.changedTouches && e.changedTouches[0];\n"
        "  if (!t) { tracking = false; startEl = null; return; }\n"
        "  finish(t.clientX, t.clientY, e.target);\n"
        "}, true);\n"
        "document.addEventListener('pointerdown', function (e) {\n"
        "  if (e.pointerType === 'touch') return;\n"
        "  var hit = match(e.target);\n"
        "  if (!hit) return;\n"
        "  begin(e.clientX, e.clientY, hit);\n"
        "}, true);\n"
        "document.addEventListener('pointerup', function (e) {\n"
        "  if (e.pointerType === 'touch') return;\n"
        "  finish(e.clientX, e.clientY, e.target);\n"
        "}, true);"
    )


def gesture_drag_event_source(selector: str = _GESTURE_DRAG_SELECTOR) -> str:
    """Custom-code EVENT: dragstart on draggable / sortable handles."""
    sel = json.dumps(str(selector or _GESTURE_DRAG_SELECTOR))
    return (
        "var SELECTOR = " + sel + ";\n"
        + _gesture_match_helper_js()
        + "document.addEventListener('dragstart', function (e) {\n"
        "  if (match(e.target)) { trigger(); }\n"
        "}, true);"
    )


def gesture_pinch_event_source(selector: str = _GESTURE_PINCH_SELECTOR) -> str:
    """Custom-code EVENT: two-finger pinch (distance increase) on zoom/map surfaces."""
    sel = json.dumps(str(selector or _GESTURE_PINCH_SELECTOR))
    return (
        "var SELECTOR = " + sel + ";\n"
        "var startDist = 0;\n"
        + _gesture_match_helper_js()
        + "function dist(touches) {\n"
        "  if (!touches || touches.length < 2) return 0;\n"
        "  var a = touches[0], b = touches[1];\n"
        "  var dx = a.clientX - b.clientX, dy = a.clientY - b.clientY;\n"
        "  return Math.sqrt(dx * dx + dy * dy);\n"
        "}\n"
        "document.addEventListener('touchstart', function (e) {\n"
        "  if (!match(e.target) || !e.touches || e.touches.length < 2) return;\n"
        "  startDist = dist(e.touches);\n"
        "}, true);\n"
        "document.addEventListener('touchmove', function (e) {\n"
        "  if (!startDist || !match(e.target) || !e.touches || e.touches.length < 2) return;\n"
        "  var d = dist(e.touches);\n"
        "  if (d - startDist > 30) { startDist = 0; trigger(); }\n"
        "}, true);\n"
        "document.addEventListener('touchend', function () { startDist = 0; }, true);"
    )


def gesture_pull_event_source(selector: str = _GESTURE_PULL_SELECTOR) -> str:
    """Custom-code EVENT: downward pull near the top of a pull-to-refresh surface."""
    sel = json.dumps(str(selector or _GESTURE_PULL_SELECTOR))
    return (
        "var SELECTOR = " + sel + ";\n"
        "var startY = 0, tracking = false;\n"
        + _gesture_match_helper_js()
        + "document.addEventListener('touchstart', function (e) {\n"
        "  if (!match(e.target)) return;\n"
        "  var t = e.changedTouches && e.changedTouches[0];\n"
        "  if (!t) return;\n"
        "  startY = t.clientY; tracking = true;\n"
        "}, true);\n"
        "document.addEventListener('touchend', function (e) {\n"
        "  if (!tracking || !match(e.target)) { tracking = false; return; }\n"
        "  tracking = false;\n"
        "  var t = e.changedTouches && e.changedTouches[0];\n"
        "  if (!t) return;\n"
        "  var dy = t.clientY - startY;\n"
        "  if (dy > 60 && (window.scrollY || 0) < 8) { trigger(); }\n"
        "}, true);"
    )


def gesture_long_press_event_source(selector: str = _GESTURE_LONG_PRESS_SELECTOR) -> str:
    """Custom-code EVENT: ~500ms press-and-hold (gesture_probe long-press parity)."""
    sel = json.dumps(str(selector or _GESTURE_LONG_PRESS_SELECTOR))
    return (
        "var SELECTOR = " + sel + ";\n"
        "var timer = null;\n"
        + _gesture_match_helper_js()
        + "function clear() { if (timer) { clearTimeout(timer); timer = null; } }\n"
        "document.addEventListener('pointerdown', function (e) {\n"
        "  if (!match(e.target)) return;\n"
        "  clear();\n"
        "  timer = setTimeout(function () { timer = null; trigger(); }, 500);\n"
        "}, true);\n"
        "document.addEventListener('pointerup', clear, true);\n"
        "document.addEventListener('pointercancel', clear, true);\n"
        "document.addEventListener('pointermove', function (e) {\n"
        "  if (!timer) return;\n"
        "  if (Math.abs(e.movementX || 0) + Math.abs(e.movementY || 0) > 8) clear();\n"
        "}, true);"
    )


_GESTURE_TRIGGER_SOURCES = {
    "gestureswipe": gesture_swipe_event_source,
    "gesturedrag": gesture_drag_event_source,
    "gesturepinch": gesture_pinch_event_source,
    "gesturepull": gesture_pull_event_source,
    "gesturelongpress": gesture_long_press_event_source,
}

# Launch / GTM heal filter keys → the same custom-code factories AEP uses.
GESTURE_EVENT_SOURCE_BY_FILTER_KEY = {
    "swipe": gesture_swipe_event_source,
    "drag_and_drop": gesture_drag_event_source,
    "pinch_zoom": gesture_pinch_event_source,
    "pull_to_refresh": gesture_pull_event_source,
    "long_press": gesture_long_press_event_source,
}


def event_delegate_for_trigger(trigger: str) -> str:
    """Map a recipe trigger to a Core event delegate id (default: click)."""
    return TRIGGER_EVENT_DELEGATES.get(str(trigger or "").strip().lower(), CORE_CLICK_EVENT_DELEGATE)


def event_settings_for(trigger: str, element_selector: str = "") -> Dict[str, Any]:
    """Trigger settings honoring a per-element selector override.

    A bare ``{"elementSelector": …}`` override loses trigger-specific settings that MUST
    survive — enters-viewport (formview) would re-fire on every scroll pass without
    ``frequency: firstEntry``. Click/submit/focus/change deliberately stay selector-only:
    those exact shapes are live-proven.
    """
    t = str(trigger or "").strip().lower()
    sel = str(element_selector or "").strip()
    if t == "formabandon":
        # custom-code event: the "scoping" lives INSIDE the source (schema allows ONLY
        # {source}; elementSelector would be rejected — additionalProperties: false).
        return {"source": form_abandon_event_source(sel or "form")}
    if t == "searchsubmit":
        return {"source": search_submit_event_source(sel or INPUT_TYPE_SEARCH)}
    if t == "scroll":
        # custom-code event: milestones live in the source; no elementSelector allowed.
        return {"source": scroll_depth_event_source()}
    if t == "horizontalscroll":
        return {"source": horizontal_scroll_depth_event_source()}
    if t in _GESTURE_TRIGGER_SOURCES:
        factory = _GESTURE_TRIGGER_SOURCES[t]
        if t == "gestureswipe":
            return {
                "source": factory(sel, debounce_key="aep") if sel else factory(debounce_key="aep")
            }
        return {"source": factory(sel) if sel else factory()}
    if not sel:
        return default_event_settings(trigger)
    settings: Dict[str, Any] = {"elementSelector": sel}
    # Selector overrides must keep trigger-required settings. Dropping hover ``delay``
    # (schema minimum 1) makes Core Hover never fire; dropping ``frequency`` on
    # enters-viewport impressions re-fires on every scroll pass.
    base = default_event_settings(trigger)
    if isinstance(base, dict):
        if "frequency" in base:
            settings["frequency"] = base["frequency"]
        if "delay" in base:
            settings["delay"] = base["delay"]
    return settings


def default_event_settings(trigger: str) -> Dict[str, Any]:
    """Default Core event settings for a trigger. Click/submit need an element selector;
    scroll uses a custom-code milestone source (25/50/75/100)."""
    t = str(trigger or "").strip().lower()
    if t == "click":
        return {
            "elementSelector": 'a, button, [role="button"], input[type="submit"], input[type="button"]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "submit":
        return {"elementSelector": "form"}
    if t == "searchsubmit":
        return {"source": search_submit_event_source()}
    if t == "scroll":
        return {"source": scroll_depth_event_source()}
    if t == "horizontalscroll":
        return {"source": horizontal_scroll_depth_event_source()}
    if t == "mouseover":
        # Widened 2026-07-12 (hover closure run): the audited hover surfaces are not only
        # links/buttons — tooltip triggers, hover-dropdown wraps and zoomable images all
        # carry their own markers. Remaining caveat is probe-side, not selector-side: Core's
        # hover delegate needs real mouse enter events (WBS 7.4 real-mouse item).
        return {
            "elementSelector": 'a, button, [role="button"], img, [aria-haspopup], '
                               '[data-hover], [data-tooltip], [class*="dropdown" i], '
                               '[class*="hover" i]',
            # Core's hover schema requires delay >= 1 (oneOf number minimum 1) — delay: 0 is
            # out-of-contract and the delegate NEVER fires (proven live 2026-07-13: zero
            # beacons on trusted dwell+wiggle hovers; schema pulled from the live extension
            # package). 100ms = hover-intent threshold, filters drive-by mouse crossings.
            "delay": 100,
        }
    if t == "focus":
        # Form-start: the REAL Core focus event scoped to form fields (live-verified 2026-07-05;
        # settings schema = elementSelector + bubble flags, same as click). Selector-only, like
        # submit. NOTE: fires on EVERY field focus, not once per form — Core has no frequency
        # setting on focus; multi-fire per form is a documented caveat, refine later if needed.
        return {"elementSelector": LABEL_FORM_INPUT_FORM_TEXTAREA_FORM_SELECT}
    if t == "dropdown":
        # Dropdown / menu: click-to-open scoped to the SAME controls dropdown_probe detects
        # (services.interaction_probes.dropdown_probe.DROPDOWN_SELECTOR). A native <select> is
        # semantically a "change"; click-to-open is a valid first interaction and the change-trigger
        # refinement is deferred to live validation. Menu containers ([role=menu]/listbox) are
        # intentionally omitted — probing those false-PASSed on link clicks inside the list.
        return {
            "elementSelector": (
                'select, [role="combobox"], [aria-haspopup], [aria-expanded], '
                ".nav-dropdown-toggle, [class*='dropdown-toggle' i]"
            ),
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
            "elementSelector": LABEL_FORM_INPUT_FORM_TEXTAREA_FORM_SELECT,
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "formview":
        # Form-load / form-view: fire once when a form scrolls into view. enters-viewport
        # schema live-verified 2026-07-05: elementSelector REQUIRED, frequency enum
        # firstEntry|everyEntry.
        return {"elementSelector": "form", "frequency": "firstEntry"}
    if t == "login":
        # Login attempt: click on a login form's submit control (or a standalone login
        # button). Ground truth: real logins surface as linkClicks on this click.
        return {
            "elementSelector": 'form[id*="login" i] [type="submit"], '
                               'form[class*="login" i] [type="submit"], '
                               'form[action*="login" i] [type="submit"], '
                               'form[name*="login" i] [type="submit"], '
                               'button[id*="login" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "signup":
        return {
            "elementSelector": 'form[id*="signup" i] [type="submit"], '
                               'form[class*="signup" i] [type="submit"], '
                               'form[id*="register" i] [type="submit"], '
                               'form[class*="register" i] [type="submit"], '
                               'form[action*="register" i] [type="submit"], '
                               'button[id*="signup" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "forgotpassword":
        # Both the entry link ("Forgot password?") and the reset form's submit count as the
        # begin step; the completion page is cross-domain territory (documented caveat).
        return {
            "elementSelector": 'a[id*="forgot" i], a[class*="forgot" i], a[href*="forgot" i], '
                               'button[id*="forgot" i], form[id*="forgot" i] [type="submit"], '
                               'a[href*="reset-password" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "sociallogin":
        # Provider buttons rendered in iframes are unreachable from Launch (documented
        # limitation); same-document buttons follow the data-provider / social-class
        # conventions.
        return {
            "elementSelector": '[data-provider], button[class*="social" i], '
                               'a[class*="social" i], a[href*="oauth" i], a[href*="/auth/" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "filterselect":
        # Filter chips/toggles (click). [data-filter] is the strong convention; class-based
        # variants cover the rest.
        return {
            "elementSelector": '[data-filter], [class*="filter" i] button[aria-pressed], '
                               '[class*="filter" i] input[type="checkbox"], '
                               '[aria-label*="filter" i] button',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "sortselect":
        return {"elementSelector": 'select[id*="sort" i], select[name*="sort" i], '
                                   'select[class*="sort" i], [data-sort]'}
    if t == "checkboxchange":
        # Consent checkboxes belong to the CMP, never to interaction analytics.
        return {"elementSelector": 'input[type="checkbox"]:not([name*="consent" i])'
                                   ':not([id*="consent" i]):not([class*="consent" i])'}
    if t == "radiochange":
        return {"elementSelector": 'input[type="radio"]'}
    if t == "modalclick":
        # Decision points inside a dialog — the clicked button's text (Confirm/Cancel/OK)
        # rides into webInteraction.name. Esc/backdrop dismissals are invisible to a click
        # rule (documented undercount). [role="alertdialog"] is ARIA's confirmation-dialog
        # role — live miss 2026-07-13: a confirm card with that role (no "modal" in any
        # class) never matched, so Confirmation dialogs stayed FAIL with the rule deployed.
        return {
            "elementSelector": 'dialog button, [role="dialog"] button, '
                               '[role="alertdialog"] button, [aria-modal="true"] '
                               'button, .modal button, [class*="modal" i] button',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "carouselclick":
        # Trusted user clicks on carousel controls ONLY — auto-rotate must never emit
        # (guaranteed by the click delegate; a slide-change listener would capture it).
        return {
            "elementSelector": '[class*="carousel" i] button, [class*="slider" i] button, '
                               '.slick-arrow, .slick-dots button, '
                               '.swiper-button-next, .swiper-button-prev, '
                               '[class*="carousel" i] [class*="dot" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "mediaplay":
        # Native media delegate: fires on user-initiated playback of the matched element.
        # Autoplay/muted still fires the DOM play event — sites with autoplay hero video
        # need a doorman; documented, not defaulted.
        return {"elementSelector": "video"}
    if t == "tabclick":
        # ARIA contract only — class-based "tab" strings collide with too much (tables,
        # tabular, ...). Keyboard activation of tabs also emits click via most tab widgets;
        # pure-JS keyboard tabs are a documented miss.
        return {
            "elementSelector": '[role="tab"]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "multiselectchange":
        # Fires once per option toggle by nature of `change` on select[multiple] —
        # documented as per-toggle (no debounce primitive in Core).
        return {"elementSelector": "select[multiple]"}
    if t == "drawerclick":
        return {
            "elementSelector": '[data-drawer], button[class*="drawer" i], '
                               '[aria-controls][aria-expanded][class*="drawer" i], '
                               'button[aria-label*="drawer" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "hamburgerclick":
        return {
            "elementSelector": (
                "[aria-label*='menu' i], [aria-label*='toggle' i], "
                ".hamburger, .hamburger-menu, "
                'button[class*="hamburger" i], [class*="hamburger" i], '
                "[data-menu-toggle], button[class*='menu-toggle' i], "
                ".navbar-toggler, button[aria-expanded][aria-controls], "
                "button[aria-label*='menu' i][aria-expanded]"
            ),
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "menuclick":
        return {
            "elementSelector": "nav:not([role='banner']) a[href], "
                               "[role='navigation']:not([aria-label*='breadcrumb' i]) a[href]",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "breadcrumbclick":
        return {
            "elementSelector": "[aria-label='breadcrumb'] a[href], .breadcrumb a[href], "
                               "ol.breadcrumb a[href], nav[aria-label*='breadcrumb' i] a[href]",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "paginationclick":
        return {
            "elementSelector": "a[aria-label*='next' i], a[aria-label*='previous' i], "
                               "[role='navigation'][aria-label*='pagin' i] a[href], "
                               ".pagination a[href], .page-link, button[aria-label='Next'], "
                               "button[aria-label='Previous']",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "sidebarclick":
        return {
            "elementSelector": "aside a[href], [role='complementary'] a[href], "
                               ".sidebar-nav a[href], .sidebar a[href]",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "anchorclick":
        # In-page anchors only; exclude bare "#" / javascript: void patterns via href^='#'.
        return {
            "elementSelector": "a[href^='#']",
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "gestureswipe":
        return {"source": gesture_swipe_event_source(debounce_key="aep")}
    if t == "gesturedrag":
        return {"source": gesture_drag_event_source()}
    if t == "gesturepinch":
        return {"source": gesture_pinch_event_source()}
    if t == "gesturepull":
        return {"source": gesture_pull_event_source()}
    if t == "gesturelongpress":
        return {"source": gesture_long_press_event_source()}
    if t == "fileupload":
        return {"elementSelector": 'input[type="file"]'}
    if t == "popupimpression":
        # Impression = the denominator for popup CTR. firstEntry caps it at one per element
        # per page view.
        return {
            "elementSelector": '[class*="popup" i], [role="alertdialog"], '
                               '[class*="lightbox" i][class*="open" i]',
            "frequency": "firstEntry",
        }
    if t == "overlayimpression":
        # [class*="fullscreen" i]: the key this recipe closes IS fullscreen_overlay, and real
        # fullscreen layers are classed "…-fullscreen"/"fullscreen-…" at least as often as
        # "overlay" (live miss 2026-07-13: an opened role=dialog fullscreen layer matched none
        # of the original rungs, so the impression rule could never fire on it).
        return {
            "elementSelector": '[class*="overlay" i], [class*="takeover" i], '
                               '[class*="interstitial" i], [class*="fullscreen" i]',
            "frequency": "firstEntry",
        }
    if t == "textinput":
        # Free-text entry. Mirrors input_probe's text selector but EXCLUDES OTP-shaped
        # boxes (they are type=text too — the OTP recipe owns them; exclusions keep the
        # input_fields batch selectors pairwise disjoint).
        return {
            "elementSelector": 'input[type="text"]:not([role="searchbox"])'
                               ':not([name*="otp" i]):not([id*="otp" i])'
                               ':not([inputmode="numeric"][maxlength="1"]), '
                               'textarea',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "datechange":
        return {
            "elementSelector": 'input[type="date"], input[type="datetime-local"], '
                               '.datepicker, [class*="datepicker" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "otpchange":
        # Mirrors input_probe's OTP selector. The payload carries only %this.name% —
        # digits are credentials and never leave the page.
        return {
            "elementSelector": 'input[autocomplete="one-time-code"], '
                               'input[inputmode="numeric"][maxlength="1"], '
                               'input[name*="otp" i], input[id*="otp" i], '
                               'input[aria-label*="otp" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "alertpopupclick":
        # Buttons inside alert surfaces (alertdialog/alert roles + the common class
        # conventions). Esc/backdrop dismissals are invisible to a click rule (same
        # documented undercount as modalclick).
        return {
            "elementSelector": '[role="alertdialog"] button, .alert-dialog button, '
                               '[class*="alert-modal" i] button, '
                               '[class*="alert-card" i] button, [role="alert"] button',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "popupclick":
        # Controls that OPEN a modal/dialog overlay (Apply Now, View Profile, Express
        # Interest). Mirrors popup_overlay_probe opener discovery — not in-dialog buttons
        # (modalclick) and not nav menu dropdown toggles.
        return {
            "elementSelector": '[data-apply-modal], [data-modal-open], [data-open-modal], '
                               '[data-popup-open], [data-bs-toggle="modal"], '
                               '[data-toggle="modal"], button[data-product], '
                               '[data-modal-target], [data-popup-target], '
                               '[data-popup-trigger], [data-modal-trigger], '
                               '.team-card[data-leader-id], [class*="view-profile" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "tooltipclick":
        # Click/tap-to-show tooltip triggers. Hover-shown tooltips belong to the hover
        # recipe (mouseover trigger) — this covers the tap/ⓘ-icon interaction.
        return {
            "elementSelector": '[data-tooltip], [data-bs-toggle="tooltip"], '
                               '[role="tooltip"], [class*="tooltip-trigger" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "imagezoomclick":
        return {
            "elementSelector": '.zoom-trigger, [data-zoom], button[aria-label*="zoom" i], '
                               '[class*="zoom" i]:not([class*="zoom-on-hover" i])',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "lightboxclick":
        return {
            "elementSelector": '[data-lightbox], .lightbox, a[rel="lightbox"], '
                               '[class*="photoswipe" i], [class*="featherlight" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "galleryclick":
        return {
            "elementSelector": '[data-gallery] a, [data-gallery] img, [data-gallery] button, '
                               '.gallery a, .gallery img, [class*="masonry" i] a',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "toastclick":
        # Legacy click-on-toast (dismiss / action). Prefer toastimpression for heals.
        return {
            "elementSelector": '.toast, .notification, [class*="toast" i], '
                               '[class*="snackbar" i], [class*="notification" i], '
                               '[role="status"][aria-live]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "toastimpression":
        # Toast APPEARANCE — Core enters-viewport + firstEntry (same pattern as
        # successmessage / errormessage). Fires when the toast is inserted or
        # scrolled into view; visitor does not need to click it.
        return {
            "elementSelector": '.toast, .notification, [class*="toast" i], '
                               '[class*="snackbar" i], [class*="notification" i], '
                               '[role="status"][aria-live]',
            "frequency": "firstEntry",
        }
    if t == "passwordtoggleclick":
        # The show/hide-password eye control. The rule captures the BUTTON's UI copy via
        # the click-name resolver — never the password field or its value.
        return {
            "elementSelector": 'button[aria-label*="password" i], '
                               '[class*="password-toggle" i], [class*="show-password" i], '
                               '[class*="hide-password" i]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "otpverifyclick":
        # The verify/submit step of an OTP flow — a click on the verify control, never
        # the digit boxes (those belong to otpchange, and their values never leave).
        return {
            "elementSelector": 'button[id*="verify" i], button[class*="verify" i], '
                               'button[id*="otp" i], [class*="otp" i] button, '
                               'form[id*="otp" i] [type="submit"]',
            "bubbleFireIfParent": True,
            "bubbleFireIfChildFired": True,
        }
    if t == "loadingimpression":
        # Loading-state impression. Spinner/loading conventions + aria-busy; deliberately
        # NO [role="progressbar"] rung — that surface belongs to progressimpression (keeps
        # the feedback batch selectors disjoint).
        return {
            "elementSelector": '.spinner, .loading, [class*="spinner" i], [aria-busy="true"]',
            "frequency": "firstEntry",
        }
    if t == "progressimpression":
        return {
            "elementSelector": 'progress, [role="progressbar"], .progress-bar, '
                               '[class*="progress-bar" i]',
            "frequency": "firstEntry",
        }
    if t == "errormessage":
        # Error-message impression: role="alert" is the accessibility contract for error
        # surfaces, plus the common class conventions. firstEntry keeps re-renders from
        # flooding (one impression per element per page view).
        return {
            "elementSelector": '[role="alert"], .error-message, .alert-danger, .alert-error, '
                               ".invalid-feedback",
            "frequency": "firstEntry",
        }
    if t == "successmessage":
        # Success-message impression. [role="status"] is included for reach (the standard
        # polite live-region), but spinners/progress also use it — the recipe pairs this
        # trigger with a condition_source doorman that filters those out.
        return {
            "elementSelector": '[role="status"], .success, .alert-success, .success-message, '
                               ".message-success",
            "frequency": "firstEntry",
        }
    if t == "blur":
        # Form-abandon: Core has NO blur/beforeunload event, so this is a best-effort placeholder that
        # fires on a scoped form-field click (overlaps form-start). True abandon needs the site's data
        # layer / custom code — flagged for live validation.
        return {
            "elementSelector": LABEL_FORM_INPUT_FORM_TEXTAREA_FORM_SELECT,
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


# Custom-code CONDITION delegate — the rule's "doorman" (first used by the form field-error
# recipe: fire the change trigger, send the event ONLY when the field is actually invalid).
# Verified 2026-07-05 against BOTH the live demo-org Core package (conditions[].id +
# settings schema: required "source" string, transformed to function(event, target)) AND
# Adobe's rule-components endpoint doc (conditions are rule_components with a
# delegate_descriptor_id + settings JSON string, related to the rule).
CORE_CUSTOM_CODE_CONDITION_DELEGATE = "core::conditions::custom-code"
# Max Frequency condition — limits how often a rule's actions may run (Tier-2 throttle).
# Settings shape verified against adobe/reactor-extension-core conditions/maxFrequency.js.
MAX_FREQUENCY_CONDITION_DELEGATE = "core::conditions::max-frequency"


def build_max_frequency_condition_payload(
    rule_id: str,
    extension_id: str,
    name: str,
    *,
    count: int = 1,
    unit: str = "second",
    order: int = 1,
) -> Dict[str, Any]:
    """POST body for a max-frequency CONDITION on an existing rule (Tier-2 throttle)."""
    return {
        "data": {
            "type": "rule_components",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": MAX_FREQUENCY_CONDITION_DELEGATE,
                "settings": json.dumps({"count": int(count), "unit": str(unit)}),
                "order": int(order),
            },
            "relationships": {
                "extension": {"data": {"id": extension_id, "type": "extensions"}},
                "rules": {"data": [{"id": rule_id, "type": "rules"}]},
            },
        }
    }


def build_rule_condition_component_payload(
    rule_id: str,
    extension_id: str,
    name: str,
    source: str,
) -> Dict[str, Any]:
    """POST body for a custom-code CONDITION rule component (the doorman).

    ``source`` is a JavaScript FUNCTION BODY returning truthy to let the rule proceed —
    Reactor wraps it into ``function(event, target) { ... }`` at build time (the package's
    declared transform). Bound to the Core extension like the event component.
    """
    return {
        "data": {
            "type": "rule_components",
            "attributes": {
                "name": name,
                "delegate_descriptor_id": CORE_CUSTOM_CODE_CONDITION_DELEGATE,
                "settings": json.dumps({"source": source}),
                "order": 0,
            },
            "relationships": {
                "extension": {"data": {"id": extension_id, "type": "extensions"}},
                "rules": {"data": [{"id": rule_id, "type": "rules"}]},
            },
        }
    }

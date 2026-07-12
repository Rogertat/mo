"""Element scoping and datalayer-push conditions for Adobe Launch heal rules."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from core.contract.generator import TrackingContract


def resolve_element_selector_for_heal(
    interaction_filter_key: str,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """Return a CSS selector that scopes click heals to the audited element."""
    element = element or {}
    key = str(interaction_filter_key or "").strip().lower()

    # Phone / WhatsApp / back-to-top always use href/class family selectors so the
    # Launch rule covers every matching link, not one accidental placement token.
    if key == "click_phone":
        return 'a[href^="tel:"]'
    if key == "click_whatsapp":
        # Prefer a single primary selector — Core Click is more reliable with one pattern.
        return 'a[href*="wa.me"], a[href*="api.whatsapp.com"], a[href*="whatsapp.com"], a[href*="whatsapp"]'
    if key == "click_to_top":
        return (
            'a[href="#"], a[href="#top"], .scroll-to-top, .back-to-top, '
            'button.scroll-top, [aria-label*="top" i], [title*="top" i]'
        )

    selector = str(element.get("selector") or "").strip()
    if selector and _looks_like_css_selector(selector):
        return selector

    # Legacy callers sometimes stuffed a CSS selector into placement_id.
    placement = str(element.get("placement_id") or "").strip()
    if placement and _looks_like_css_selector(placement):
        return placement
    return ""


_PLACEMENT_TOKENS = frozenset(
    {
        "header_nav",
        "footer",
        "body",
        "hero_banner",
        "card_listing",
        "sidebar",
        "sticky_bar",
        "carousel",
        "header",
        "nav",
        "main",
    }
)


def _looks_like_css_selector(value: str) -> bool:
    text = str(value or "").strip()
    if not text or text.lower() in _PLACEMENT_TOKENS:
        return False
    return any(ch in text for ch in ".#[:> ") or text.lower().startswith(
        ("a[", "button", "input", "div", "span", "li")
    )


def _expected_category_literal(contract: TrackingContract) -> str:
    root = str(contract.datalayer_root or "").strip()
    expected = contract.expected_datalayer_push or {}
    if not isinstance(expected, dict):
        return ""
    if root:
        payload = expected.get(root)
        if isinstance(payload, dict):
            return str(payload.get("category") or payload.get("subtype") or "").strip()
    # Flat / clickInteraction event payloads.
    return str(expected.get("category") or expected.get("subtype") or "").strip()


def _click_subtype_from_event_js(category_json: str) -> str:
    """JS that resolves subtype from nested or flat clickInteraction pushes."""
    return (
        "var data = event && (event.detail || event);\n"
        "if (!data) return false;\n"
        "var root = data.clickInteraction || data.internalCampaign || data;\n"
        "var subtype = String(\n"
        "  (root && (root.category || root.subtype)) ||\n"
        "  data.category || data.subtype || ''\n"
        ").toLowerCase();\n"
        f"return subtype === {json.dumps(category_json.lower())};"
    )


def build_datalayer_push_condition_source(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Custom-code condition body for gcoe datalayer-push rules.

    Filters clickInteraction (and legacy internalcampaignClick) so only the heal
    row's subtype/category passes — prevents every rule sharing the same eventKey
    from firing together.
    """
    category = _expected_category_literal(contract)
    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    element = element or {}

    if category:
        return _click_subtype_from_event_js(category)

    href = str(element.get("href") or "").strip().lower()
    if filter_key == "click_phone" or href.startswith("tel:"):
        return (
            "var data = event && (event.detail || event);\n"
            "if (!data) return false;\n"
            "var root = data.clickInteraction || data.internalCampaign || data;\n"
            "var subtype = String(\n"
            "  (root && (root.category || root.subtype)) ||\n"
            "  data.category || data.subtype || ''\n"
            ").toLowerCase();\n"
            "if (subtype === 'click to phone' || subtype === 'phone click') "
            "return true;\n"
            "var target = event && event.element;\n"
            "if (target && target.tagName === 'A') {\n"
            "  var h = String(target.getAttribute('href') || '').toLowerCase();\n"
            "  if (h.indexOf('tel:') === 0) return true;\n"
            "}\n"
            "return false;"
        )

    if filter_key == "click_whatsapp":
        return (
            "var data = event && (event.detail || event);\n"
            "if (!data) return false;\n"
            "var root = data.clickInteraction || data.internalCampaign || data;\n"
            "var subtype = String(\n"
            "  (root && (root.category || root.subtype)) ||\n"
            "  data.category || data.subtype || ''\n"
            ").toLowerCase();\n"
            "if (subtype === 'click to whatsapp' || subtype === 'whatsapp click') "
            "return true;\n"
            "var target = event && event.element;\n"
            "if (target && target.tagName === 'A') {\n"
            "  var h = String(target.getAttribute('href') || '').toLowerCase();\n"
            "  if (h.indexOf('wa.me') >= 0 || h.indexOf('whatsapp') >= 0) return true;\n"
            "}\n"
            "return false;"
        )

    return ""


def build_heal_click_push_source(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """
    JavaScript for a Core Custom Code action that pushes the site-aligned
    adobeDataLayer clickInteraction payload when the audited element is clicked.

    label is resolved from the clicked element at runtime; category uses the
    blueprint literal so phone / WhatsApp / back-to-top rules stay distinct.
    """
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "clickInteraction"
    category = _expected_category_literal(contract)
    if not raw_event or not category:
        return ""

    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    category_json = json.dumps(category)
    return (
        "var el = event && event.element;\n"
        "var text = '';\n"
        "if (el) {\n"
        "  text = String(el.textContent || el.innerText || '')\n"
        "    .replace(/\\s+/g, ' ').trim();\n"
        "}\n"
        f"var payload = {{ event: {event_name}, {root_json}: "
        f"{{ label: text, category: {category_json}, subtype: {category_json} }} }};\n"
        "window.adobeDataLayer = window.adobeDataLayer || [];\n"
        "window.adobeDataLayer.push(payload);"
    )


def stamp_heal_rule_scope_on_metric(
    metric: Dict[str, Any],
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Attach element selector and datalayer condition metadata to a heal metric."""
    result = dict(metric)
    meta = dict(result.get("metadata") or {}) if isinstance(result.get("metadata"), dict) else {}
    selector = resolve_element_selector_for_heal(contract.interaction_filter_key, element)
    condition = build_datalayer_push_condition_source(contract, element)
    if selector:
        meta["element_selector"] = selector
    if condition:
        meta["heal_condition_source"] = condition
    push_source = build_heal_click_push_source(contract, element)
    if selector and push_source:
        meta["heal_datalayer_push_source"] = push_source
    if meta:
        result["metadata"] = meta
    return result


__all__ = [
    "build_datalayer_push_condition_source",
    "build_heal_click_push_source",
    "resolve_element_selector_for_heal",
    "stamp_heal_rule_scope_on_metric",
]

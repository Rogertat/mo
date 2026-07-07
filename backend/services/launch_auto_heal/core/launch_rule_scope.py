"""Element scoping and datalayer-push conditions for Adobe Launch heal rules."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from services.tracking_contract_generator import TrackingContract


def resolve_element_selector_for_heal(
    interaction_filter_key: str,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """Return a CSS selector that scopes click heals to the audited element."""
    element = element or {}
    selector = str(
        element.get("placement_id") or element.get("selector") or ""
    ).strip()
    if selector:
        return selector

    key = str(interaction_filter_key or "").strip().lower()
    if key == "click_phone":
        return 'a[href^="tel:"]'
    if key == "click_whatsapp":
        return 'a[href*="wa.me"], a[href*="whatsapp"]'
    return ""


def _expected_category_literal(contract: TrackingContract) -> str:
    root = str(contract.datalayer_root or "").strip()
    expected = contract.expected_datalayer_push or {}
    if not root or not isinstance(expected, dict):
        return ""
    payload = expected.get(root)
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("category") or "").strip()


def build_datalayer_push_condition_source(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Custom-code condition body for gcoe datalayer-push rules.

    Filters internalcampaignClick (and similar) so only the heal row's payload
    passes — prevents every rule sharing the same eventKey from firing together.
    """
    root = str(contract.datalayer_root or "").strip()
    category = _expected_category_literal(contract)
    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    element = element or {}

    if category and root:
        category_json = json.dumps(category)
        return (
            f"var data = event && (event.detail || event);\n"
            f"var root = data && data[{json.dumps(root)}];\n"
            f"if (!root) return false;\n"
            f"return String(root.category || '').toLowerCase() === "
            f"{json.dumps(category.lower())};"
        )

    href = str(element.get("href") or "").strip().lower()
    if filter_key == "click_phone" or href.startswith("tel:"):
        return (
            "var data = event && (event.detail || event);\n"
            "var ic = data && data.internalCampaign;\n"
            "if (ic && String(ic.category || '').toLowerCase() === 'phone click') "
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
            "var ic = data && data.internalCampaign;\n"
            "if (ic && String(ic.category || '').toLowerCase() === 'whatsapp click') "
            "return true;\n"
            "var target = event && event.element;\n"
            "if (target && target.tagName === 'A') {\n"
            "  var h = String(target.getAttribute('href') || '').toLowerCase();\n"
            "  if (h.indexOf('wa.me') >= 0 || h.indexOf('whatsapp') >= 0) return true;\n"
            "}\n"
            "return false;"
        )

    return ""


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
    if meta:
        result["metadata"] = meta
    return result


__all__ = [
    "build_datalayer_push_condition_source",
    "resolve_element_selector_for_heal",
    "stamp_heal_rule_scope_on_metric",
]

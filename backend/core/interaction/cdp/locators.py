"""Locator helpers for CDP interaction inventory (Phase 5 / E5-S1)."""

from __future__ import annotations

from typing import Any, Dict


def build_cdp_locator(control: Dict[str, Any]) -> Dict[str, Any]:
    """Return the preferred locator payload for one discovered CDP control."""
    selector = str(control.get("selector") or "").strip()
    if selector:
        return {
            "primary": {
                "kind": "css",
                "value": selector,
            },
            "selector": selector,
            "selector_unique": bool(control.get("selector_unique", True)),
            "selector_source": str(control.get("selector_source") or "cdp_discovery"),
        }

    href = str(control.get("href") or "").strip()
    text = str(control.get("text") or control.get("aria_label") or "").strip()
    tag = str(control.get("tag") or "").strip() or "element"
    return {
        "primary": {
            "kind": "semantic",
            "value": f"{tag}:{text or href}",
        },
        "selector": "",
        "selector_unique": False,
        "selector_source": "semantic_fallback",
    }

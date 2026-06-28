"""Filter shared interaction inventory for probe engines."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

_HOVER_SKIP_KEYS = frozenset(
    {
        "click_phone",
        "click_whatsapp",
        "scroll",
        "form",
        "search",
        "internal_search",
    }
)

_HOVER_TAGS = frozenset({"button", "input", "a"})

_FILTER_KEY_BY_LINK_KIND = {
    "tel": "click_phone",
    "whatsapp": "click_whatsapp",
}


def filter_inventory_for_hover(
    inventory: Optional[List[Dict[str, Any]]],
    *,
    limit: int = 12,
) -> List[Dict[str, Any]]:
    if not inventory:
        return []

    matched: List[Dict[str, Any]] = []
    for item in inventory:
        if not isinstance(item, dict):
            continue
        filter_key = str(item.get("interaction_filter_key") or "").strip().lower()
        if filter_key in _HOVER_SKIP_KEYS:
            continue
        if filter_key == "hover":
            matched.append(item)
            continue

        element = item.get("element") or {}
        tag = str(element.get("tag") or "").strip().lower()
        meta = item.get("element_metadata") or {}
        link_kind = str(meta.get("link_kind") or "").strip().lower()
        if link_kind in {"tel", "whatsapp"}:
            continue
        if tag in _HOVER_TAGS or filter_key in {"cta", "logo_home", "hero_banner"}:
            matched.append(item)
        if len(matched) >= limit:
            break
    return matched


def filter_inventory_for_link_kind(
    inventory: Optional[List[Dict[str, Any]]],
    link_kind: str,
    *,
    limit: int = 6,
) -> List[Dict[str, Any]]:
    if not inventory:
        return []

    target_key = _FILTER_KEY_BY_LINK_KIND.get(str(link_kind or "").strip().lower())
    if not target_key:
        return []

    matched: List[Dict[str, Any]] = []
    seen_hrefs: set[str] = set()
    for item in inventory:
        if not isinstance(item, dict):
            continue
        filter_key = str(item.get("interaction_filter_key") or "").strip().lower()
        meta = item.get("element_metadata") or {}
        meta_kind = str(meta.get("link_kind") or "").strip().lower()
        element = item.get("element") or {}
        href = str(element.get("href") or "").strip()
        if filter_key != target_key and meta_kind != link_kind:
            continue
        if href and href in seen_hrefs:
            continue
        if href:
            seen_hrefs.add(href)
        matched.append(item)
        if len(matched) >= limit:
            break
    return matched


def discovery_label(item: Dict[str, Any], *, fallback: str) -> str:
    element = item.get("element") or {}
    for key in ("text", "aria_label", "control_label"):
        value = str(element.get(key) or "").strip()
        if value:
            return value[:120]
    meta = item.get("element_metadata") or {}
    value = str(meta.get("control_label") or "").strip()
    if value:
        return value[:120]
    href = str(element.get("href") or "").strip()
    return href or fallback


def discovery_href(item: Dict[str, Any]) -> str:
    element = item.get("element") or {}
    return str(element.get("href") or "").strip()


async def resolve_locator_from_discovery(page, item: Dict[str, Any]):
    """Resolve a Playwright locator for a discovered interaction (best effort)."""
    if page is None:
        return None

    element = item.get("element") or {}
    selector = str(element.get("selector") or "").strip()
    href = str(element.get("href") or "").strip()
    tag = str(element.get("tag") or "a").strip().lower() or "a"

    if selector:
        try:
            locator = page.locator(selector)
            if await locator.count() > 0:
                return locator.first
        except Exception:
            pass

    if href:
        try:
            locator = page.locator(f'a[href="{href}"]')
            if await locator.count() > 0:
                return locator.first
        except Exception:
            pass

    return None

"""Filter shared interaction inventory for probe engines."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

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
    "image_click": "image_click",
}

_CTA_FILTER_KEYS = frozenset(
    {"cta", "logo_home", "hero_banner", "card_click", "button_click", "text_link"}
)
_CTA_SKIP_KEYS = frozenset(
    {
        "click_phone",
        "click_whatsapp",
        "scroll",
        "form",
        "search",
        "internal_search",
        "hover",
    }
)

_CTA_TAGS = frozenset({"button", "input", "a"})

_SEARCH_FILTER_KEYS = frozenset({"search", "internal_search"})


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

    target_key = _FILTER_KEY_BY_LINK_KIND.get(str(link_kind or "").strip().lower()) or str(
        link_kind or ""
    ).strip().lower()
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


def discovery_selector(item: Dict[str, Any]) -> str:
    element = item.get("element") or {}
    return str(element.get("selector") or "").strip()


def filter_inventory_for_filter_key(
    inventory: Optional[List[Dict[str, Any]]],
    filter_key: str,
    *,
    limit: int = 12,
) -> List[Dict[str, Any]]:
    if not inventory:
        return []
    target = str(filter_key or "").strip().lower()
    matched: List[Dict[str, Any]] = []
    for item in inventory:
        if not isinstance(item, dict):
            continue
        key = str(item.get("interaction_filter_key") or "").strip().lower()
        meta_kind = str((item.get("element_metadata") or {}).get("interaction_kind") or "").strip().lower()
        if key == target or meta_kind == target:
            matched.append(item)
        if len(matched) >= limit:
            break
    return matched


def filter_inventory_for_cta(
    inventory: Optional[List[Dict[str, Any]]],
    *,
    limit: int = 80,
) -> List[Dict[str, Any]]:
    if not inventory:
        return []

    matched: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for item in inventory:
        if not isinstance(item, dict):
            continue
        filter_key = str(item.get("interaction_filter_key") or "").strip().lower()
        if filter_key in _CTA_SKIP_KEYS:
            continue

        element = item.get("element") or {}
        tag = str(element.get("tag") or "").strip().lower()
        meta = item.get("element_metadata") or {}
        link_kind = str(meta.get("link_kind") or "").strip().lower()
        if link_kind in {"tel", "whatsapp"}:
            continue

        class_name = str(element.get("class") or meta.get("class") or "").lower()
        is_cta = (
            filter_key in _CTA_FILTER_KEYS
            or tag in _CTA_TAGS
            or any(token in class_name for token in ("btn", "button", "cta"))
        )
        if not is_cta:
            continue

        dedupe_key = discovery_selector(item) or f"{tag}|{discovery_href(item)}|{discovery_label(item, fallback='')}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        matched.append(item)
        if len(matched) >= limit:
            break
    return matched


def filter_inventory_for_search(
    inventory: Optional[List[Dict[str, Any]]],
    *,
    limit: int = 3,
) -> List[Dict[str, Any]]:
    if not inventory:
        return []

    matched: List[Dict[str, Any]] = []
    for item in inventory:
        if not isinstance(item, dict):
            continue
        filter_key = str(item.get("interaction_filter_key") or "").strip().lower()
        if filter_key in _SEARCH_FILTER_KEYS:
            matched.append(item)
        elif filter_key == "":
            element = item.get("element") or {}
            tag = str(element.get("tag") or "").strip().lower()
            if tag == "input":
                meta = item.get("element_metadata") or {}
                subtype = str(meta.get("subtype") or meta.get("input_type") or "").lower()
                if subtype == "search" or "search" in discovery_selector(item).lower():
                    matched.append(item)
        if len(matched) >= limit:
            break
    return matched


async def collect_cta_locators_from_inventory(
    page,
    inventory: Optional[List[Dict[str, Any]]],
    *,
    limit: int = 80,
    filter_keys: Optional[Sequence[str]] = None,
) -> List[tuple]:
    """Return (locator, discovery_item) pairs for visible CTA inventory entries."""
    if page is None or not inventory:
        return []

    if filter_keys:
        scoped: List[Dict[str, Any]] = []
        allowed = {str(k).strip().lower() for k in filter_keys if str(k).strip()}
        for key in allowed:
            scoped.extend(filter_inventory_for_filter_key(inventory, key, limit=limit))
        # The classifier deliberately leaves generic clicks unclassified (no default key), so a
        # scope containing the GENERIC click keys must also pick up unclassified CTA-shaped items
        # by tag — otherwise a button_click/text_link/cta-scoped audit probes nothing on pages
        # whose buttons/links carry no placement/link-kind signal (vasopotweb, 2026-07-02).
        generic = allowed & {"cta", "button_click", "text_link"}
        if generic:
            for item in filter_inventory_for_cta(inventory, limit=limit):
                key = str(item.get("interaction_filter_key") or "").strip().lower()
                if key:
                    continue  # classified items were already handled per-key above
                tag = str((item.get("element") or {}).get("tag") or "").strip().lower()
                tag_key = (
                    "button_click"
                    if tag in ("button", "input")
                    else ("text_link" if tag == "a" else "")
                )
                if "cta" in generic or (tag_key and tag_key in generic):
                    scoped.append(item)
        seen_markers: set = set()
        source_items = []
        for item in scoped:
            marker = item.get("discovery_id") or discovery_selector(item) or str(id(item))
            if marker in seen_markers:
                continue
            seen_markers.add(marker)
            source_items.append(item)
    else:
        source_items = filter_inventory_for_cta(inventory, limit=limit)

    pairs: List[tuple] = []
    for item in source_items:
        locator = await resolve_locator_from_discovery(page, item)
        if locator is None:
            continue
        try:
            if not await locator.is_visible():
                continue
        except Exception:
            continue
        pairs.append((locator, item))
    return pairs


async def resolve_locator_from_discovery(page, item: Dict[str, Any]):
    """Resolve a Playwright locator for a discovered interaction (best effort).

    When the stored selector is AMBIGUOUS (class-based selectors like ``a.category-card`` match
    every sibling card), disambiguate with the item's href — otherwise every sibling resolves to
    the FIRST match and the audit clicks the same element repeatedly (vasopotweb: all four
    category cards probed as 'Vases', 2026-07-02)."""
    if page is None:
        return None

    element = item.get("element") or {}
    selector = str(element.get("selector") or "").strip()
    href = str(element.get("href") or "").strip()

    if selector:
        try:
            locator = page.locator(selector)
            count = await locator.count()
            if count == 1:
                return locator.first
            if count > 1:
                if href:
                    try:
                        scoped = page.locator(f'{selector}[href="{href}"]')
                        if await scoped.count() > 0:
                            return scoped.first
                    except Exception:
                        pass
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

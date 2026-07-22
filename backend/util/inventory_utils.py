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
    {"logo_home", "hero_banner", "card_click", "button_click", "text_link"}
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
        "hover_dropdown",
        "dropdown",
        "hover_animation",
        "hover_tooltip",
        "hover_zoom",
    }
)

# Handled by dedicated interaction probes — exclude from GTM/Launch CTA click inventory.
_PROBE_OWNED_CTA_KEYS = frozenset(
    {
        "click_phone",
        "click_whatsapp",
        "image_click",
        "click_to_top",
        "hover_dropdown",
        "dropdown",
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
        if tag in _HOVER_TAGS or filter_key in {"logo_home", "hero_banner", "button_click"}:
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


def inventory_control_label(item: Dict[str, Any]) -> str:
    """Label for a discovered control when live DOM text is empty or unavailable."""
    return discovery_label(item, fallback="")


def discovery_href(item: Dict[str, Any]) -> str:
    element = item.get("element") or {}
    return str(element.get("href") or "").strip()


def discovery_selector(item: Dict[str, Any]) -> str:
    element = item.get("element") or {}
    return str(element.get("selector") or "").strip()


def cta_inventory_dedupe_key(item: Dict[str, Any]) -> str:
    """
    Unique key for CTA inventory rows.

    Shared class selectors (e.g. div.team-card on leadership grids) must not collapse
    every sibling card into one audited CTA.
    """
    discovery_id = str(item.get("discovery_id") or "").strip()
    if discovery_id:
        return discovery_id

    element = item.get("element") or {}
    meta = item.get("element_metadata") or {}
    tag = str(element.get("tag") or "").strip().lower()
    selector = discovery_selector(item)
    href = discovery_href(item)
    label = discovery_label(item, fallback="")
    section = str(
        meta.get("section_heading")
        or meta.get("card_context")
        or element.get("nearest_heading")
        or ""
    ).strip()
    element_id = str(element.get("id") or meta.get("element_id") or "").strip()
    leader_id = str(
        element.get("data-leader-id")
        or element.get("data_leader_id")
        or meta.get("data_leader_id")
        or ""
    ).strip()

    if leader_id:
        return f"leader:{leader_id}"
    if element_id:
        return f"id:{element_id}"
    if section:
        return f"{selector or tag}|{href}|{section.lower()}"
    if label:
        return f"{selector or tag}|{href}|{label.lower()}"
    return selector or f"{tag}|{href}"


def inventory_card_context(item: Dict[str, Any]) -> str:
    """Best-effort section/card label from a discovery inventory row."""
    element = item.get("element") or {}
    meta = item.get("element_metadata") or {}
    section = str(
        meta.get("section_heading")
        or meta.get("card_context")
        or element.get("nearest_heading")
        or ""
    ).strip()
    if section:
        return section[:120]
    text = str(element.get("text") or discovery_label(item, fallback="")).strip()
    if not text:
        return ""
    for sep in (" VIEW PROFILE", " View Profile", " Managing", " Chief"):
        if sep in text:
            return text.split(sep)[0].strip()[:120]
    return text[:120]


def inventory_disambiguation_snippets(item: Dict[str, Any]) -> List[str]:
    """Text snippets used to pick the correct sibling when a selector matches many nodes."""
    element = item.get("element") or {}
    meta = item.get("element_metadata") or {}
    text = str(element.get("text") or discovery_label(item, fallback="")).strip()
    section = inventory_card_context(item)
    snippets: List[str] = []
    if section:
        snippets.append(section)
    if text:
        snippets.append(text[:80])
        for sep in (" VIEW PROFILE", " View Profile", " Managing", " Chief"):
            if sep in text:
                lead = text.split(sep)[0].strip()
                if lead and lead not in snippets:
                    snippets.append(lead)
                break
        first_two = " ".join(text.split()[:2]).strip()
        if first_two and first_two not in snippets:
            snippets.append(first_two)
    out: List[str] = []
    seen: set = set()
    for snippet in snippets:
        key = snippet.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(snippet.strip())
    return out


async def _card_heading_text(locator) -> str:
    try:
        return str(
            await locator.evaluate(
                """(el) => {
                  try {
                    const h = el.querySelector('h1,h2,h3,h4,h5,h6');
                    return h ? String(h.innerText || h.textContent || '').replace(/\\s+/g, ' ').trim() : '';
                  } catch (e) { return ''; }
                }"""
            )
            or ""
        ).strip()
    except Exception:
        return ""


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
        meta = item.get("element_metadata") or {}
        meta_kind = str(meta.get("interaction_kind") or meta.get("link_kind") or "").strip().lower()
        if key == target or meta_kind == target:
            matched.append(item)
        if len(matched) >= limit:
            break
    return matched


def discovered_filter_keys_in_inventory(
    inventory: Optional[List[Dict[str, Any]]],
    keys: Optional[set[str]] = None,
) -> set[str]:
    found: set[str] = set()
    for item in inventory or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("interaction_filter_key") or "").strip().lower()
        if not key:
            continue
        if keys is None or key in keys:
            found.add(key)
    return found


def filter_keys_in_inventory_pairs(
    inventory_pairs: Optional[Sequence[tuple]],
) -> set[str]:
    keys: set[str] = set()
    for pair in inventory_pairs or []:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        item = pair[1]
        if not isinstance(item, dict):
            continue
        key = str(item.get("interaction_filter_key") or "").strip().lower()
        if key:
            keys.add(key)
    return keys


async def supplement_resolved_inventory_pairs(
    page,
    inventory: Optional[List[Dict[str, Any]]],
    inventory_pairs: List[tuple],
    filter_keys: Optional[Sequence[str]],
) -> List[tuple]:
    """
    Second-chance resolve for scoped keys discovery found but the first collect pass missed.

    This closes coverage gaps where discovery inventory lists text_link/card_click controls
    but locator resolution or visibility checks failed on the initial pass.
    """
    if page is None or not inventory or not filter_keys:
        return inventory_pairs

    allowed = {
        str(key or "").strip().lower()
        for key in filter_keys
        if str(key or "").strip()
    } - _PROBE_OWNED_CTA_KEYS
    if not allowed:
        return inventory_pairs

    discovered = discovered_filter_keys_in_inventory(inventory, allowed)
    resolved = filter_keys_in_inventory_pairs(inventory_pairs)
    missing_keys = discovered - resolved
    if not missing_keys:
        return inventory_pairs

    supplemented = list(inventory_pairs)
    paired_ids = {
        str((pair[1] or {}).get("discovery_id") or "").strip()
        for pair in supplemented
        if isinstance(pair, (list, tuple))
        and len(pair) >= 2
        and isinstance(pair[1], dict)
        and str((pair[1] or {}).get("discovery_id") or "").strip()
    }

    for key in sorted(missing_keys):
        for item in filter_inventory_for_filter_key(inventory, key, limit=8):
            discovery_id = str(item.get("discovery_id") or "").strip()
            if discovery_id and discovery_id in paired_ids:
                continue
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            try:
                await locator.scroll_into_view_if_needed(timeout=3500)
                await page.wait_for_timeout(200)
            except Exception:
                pass
            supplemented.append((locator, item))
            if discovery_id:
                paired_ids.add(discovery_id)

    return supplemented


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
        interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
        if interaction_kind in {"hover_dropdown", "dropdown"}:
            continue
        if any(
            token in class_name
            for token in (
                "nav-dropdown-toggle",
                "dropdown-toggle",
                "menu-toggle",
            )
        ):
            continue
        is_cta = (
            filter_key in _CTA_FILTER_KEYS
            or tag in _CTA_TAGS
            or any(token in class_name for token in ("btn", "button", "cta"))
        )
        if not is_cta:
            continue

        dedupe_key = cta_inventory_dedupe_key(item)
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
            elif tag == "button":
                cls = str(element.get("class") or element.get("cls") or "").lower()
                aria = str(element.get("aria-label") or element.get("ariaLabel") or "").lower()
                try:
                    from core.interaction.discovery.gtm_click_segregation import class_has_search_pattern
                    is_search_button = class_has_search_pattern(cls) or "search" in aria
                except Exception:
                    is_search_button = "search" in cls or "search" in aria
                if is_search_button or "search" in discovery_selector(item).lower():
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
            if key in _PROBE_OWNED_CTA_KEYS:
                continue
            scoped.extend(filter_inventory_for_filter_key(inventory, key, limit=limit))
        # The classifier deliberately leaves generic clicks unclassified (no default key), so a
        # scope containing the GENERIC click keys must also pick up unclassified CTA-shaped items
        # by tag — otherwise a button_click/text_link/cta-scoped audit probes nothing on pages
        # whose buttons/links carry no placement/link-kind signal (vasopotweb, 2026-07-02).
        generic = allowed & {"button_click", "text_link"}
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
                if tag_key and tag_key in generic:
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
            try:
                await locator.scroll_into_view_if_needed(timeout=2500)
                await page.wait_for_timeout(150)
            except Exception:
                pass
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
    meta = item.get("element_metadata") or {}
    selector = str(element.get("selector") or "").strip()
    href = str(element.get("href") or "").strip()
    text = str(element.get("text") or discovery_label(item, fallback="")).strip()
    section = str(
        meta.get("section_heading")
        or meta.get("card_context")
        or element.get("nearest_heading")
        or ""
    ).strip()
    leader_id = str(
        element.get("data-leader-id")
        or element.get("data_leader_id")
        or meta.get("data_leader_id")
        or ""
    ).strip()

    if leader_id:
        try:
            scoped = page.locator(f'[data-leader-id="{leader_id}"]')
            if await scoped.count() > 0:
                return scoped.first
        except Exception:
            pass

    # Prefer an already uniqueness-verified live selector (from discovery/probe).
    unique_selector = ""
    if meta.get("selector_unique") is True:
        unique_selector = str(meta.get("selector") or "").strip()
    if not unique_selector and element.get("selector_unique") is True:
        unique_selector = str(element.get("selector") or "").strip()
    if unique_selector:
        try:
            unique_locator = page.locator(unique_selector)
            if await unique_locator.count() == 1:
                return unique_locator.first
        except Exception:
            pass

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
                if section:
                    target = section.strip().lower()
                    for idx in range(count):
                        cand = locator.nth(idx)
                        try:
                            heading = (await _card_heading_text(cand)).strip().lower()
                            if heading and heading == target:
                                return cand
                        except Exception:
                            continue
                    try:
                        scoped = page.locator(selector).filter(has_text=section)
                        if await scoped.count() > 0:
                            return scoped.first
                    except Exception:
                        pass
                for snippet in inventory_disambiguation_snippets(item):
                    try:
                        scoped = page.locator(selector).filter(has_text=snippet)
                        if await scoped.count() > 0:
                            return scoped.first
                    except Exception:
                        continue
                if text:
                    snippet = text[:80].replace('"', '\\"')
                    try:
                        scoped = page.locator(selector).filter(has_text=snippet)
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

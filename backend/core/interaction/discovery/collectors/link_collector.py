"""Collect link-based interaction candidates from a Playwright page."""

from __future__ import annotations

import logging
from typing import Any, List
from urllib.parse import urlparse

from core.constants.discovery import interaction_discovery_limit
from core.interaction.discovery.models import RawInteractionCandidate
from util.link_utils import resolve_link_kind
from core.interaction.probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_TEL_LINKS = interaction_discovery_limit("TEL_LINKS", 50)
MAX_WHATSAPP_LINKS = interaction_discovery_limit("WHATSAPP_LINKS", 50)
MAX_GENERIC_LINKS = interaction_discovery_limit("GENERIC_LINKS", 200)

# Any anchor with an href — including RELATIVE hrefs ("shop.html", "product.html?id=1"), which the
# previous prefix list (tel:/whatsapp/http/"/"/"#") silently excluded: on sites built with relative
# links (common on static hosts) the collector found ZERO text links, so text_link / logo_home /
# header-nav / footer candidates never existed (vasopotweb, 2026-07-02). javascript:/mailto: are
# filtered in code below.
LINK_SELECTOR = "a[href]"
_SKIP_HREF_SCHEMES = ("javascript:", "mailto:")


async def _visible_items(locator, limit: int) -> List[Any]:
    count = await locator.count()
    found: List[Any] = []
    for index in range(count):
        if limit > 0 and len(found) >= limit:
            break
        item = locator.nth(index)
        try:
            if await item.is_visible():
                found.append(item)
        except Exception:
            continue
    return found


async def _element_snapshot(link, *, page_url: str) -> dict:
    try:
        from core.interaction.discovery.snapshot_attrs import (
            SNAPSHOT_ATTRS_FN_JS,
            merge_attrs_into_element,
        )

        _ = page_url
        raw = await link.evaluate(
            """(el) => {
"""
            + SNAPSHOT_ATTRS_FN_JS
            + """
                const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                const href = el.href || el.getAttribute('href') || '';
                const text = clean(el.innerText || el.textContent || '');
                const aria = clean(el.getAttribute('aria-label') || '');
                const className = typeof el.className === 'string' ? el.className.trim() : '';
                const role = clean(el.getAttribute('role') || '');
                let parentContainer = '';
                try {
                    if (el.closest('header, nav, [role="navigation"]')) parentContainer = 'header';
                    else if (el.closest('footer')) parentContainer = 'footer';
                    else if (el.closest('form')) parentContainer = 'form';
                    else if (el.closest('[class*="modal" i], [role="dialog"]')) parentContainer = 'modal';
                    else if (el.closest('[class*="card" i], article, [class*="product" i]')) parentContainer = 'card';
                    else if (el.closest('[class*="floating" i], [class*="fixed" i]')) parentContainer = 'floating_widget';
                } catch (e) {}
                let selector = el.tagName.toLowerCase();
                const __aaAttrs = __aaCaptureAttrs(el);
                if (__aaAttrs.id) selector += '#' + __aaAttrs.id;
                else {
                    const preferred = Object.keys(__aaAttrs.data_attrs || {});
                    if (preferred.length) {
                        const name = preferred[0];
                        const val = String(__aaAttrs.data_attrs[name]).replace(/\\\\/g, '\\\\\\\\').replace(/"/g, '\\\\"');
                        selector = selector + '[' + name + '="' + val + '"]';
                    } else if (className) {
                        const cls = className.trim().split(/\\s+/).slice(0, 2).join('.');
                        if (cls) selector += '.' + cls;
                    }
                }
                const img = el.querySelector && el.querySelector('img[src]');
                return {
                    tag: (el.tagName || '').toLowerCase(),
                    text: text || aria,
                    href: href,
                    aria_label: aria,
                    selector: selector,
                    class: className,
                    role: role,
                    parent_container: parentContainer,
                    has_image: Boolean(img),
                    id: __aaAttrs.id,
                    data_attrs: __aaAttrs.data_attrs,
                };
            }"""
        )
        return merge_attrs_into_element(raw if isinstance(raw, dict) else {})
    except Exception:
        return {"tag": "a", "text": "", "href": "", "selector": "a"}


def _is_probable_logo_home(
    href: str,
    text: str,
    placement_id: str,
    class_blob: str = "",
) -> bool:
    """True for brand/logo home controls — including footer logos with a logo* class.

    Plain nav menu "Home" text (no logo chrome) stays a text_link.
    Logo CSS shapes: logo / logo-* / logo_* / *-logo / *_logo (see class_has_logo_pattern).
    """
    from core.interaction.discovery.gtm_click_segregation import class_has_logo_pattern

    low_href = str(href or "").strip().lower()
    low_text = str(text or "").strip().lower()
    has_logo_chrome = class_has_logo_pattern(class_blob) or low_text == "logo"

    # Any logo_* / logo-* / *_logo / *-logo class is logo_home in header or footer.
    if has_logo_chrome:
        return True

    # Header-only heuristics for image/brand home marks without a logo class.
    if placement_id != "header_nav":
        return False

    # Header menu item labeled "Home" is a text_link unless it looks like the brand logo.
    if low_text == "home":
        return False

    if low_text in {"logo", ""}:
        return True
    try:
        path = urlparse(low_href).path or "/"
        if path in {"/", ""}:
            return True
        # Relative-href sites: the home link is "index.html" (or ".../index.htm"), not "/".
        last_segment = path.rstrip("/").rsplit("/", 1)[-1]
        if last_segment in {"index.html", "index.htm"}:
            return True
    except Exception:
        pass
    return False


async def collect_link_candidates(
    page,
    *,
    page_url: str,
    project_config=None,
) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    cfg = probe_config_for_project(project_config)
    whatsapp_hosts = tuple(str(h).lower() for h in cfg["whatsapp_hosts"])
    whatsapp_schemes = tuple(str(s).lower() for s in cfg["whatsapp_schemes"])

    candidates: List[RawInteractionCandidate] = []
    tel_count = 0
    wa_count = 0
    generic_count = 0

    locator = page.locator(LINK_SELECTOR)
    items = await _visible_items(locator, MAX_TEL_LINKS + MAX_WHATSAPP_LINKS + MAX_GENERIC_LINKS)

    for link in items:
        try:
            element = await _element_snapshot(link, page_url=page_url)
            from core.interaction.element_selector import stamp_live_selector_on_element

            element = await stamp_live_selector_on_element(link, element)
            href = str(element.get("href") or "").strip()
            if not href:
                continue
            if href.lower().startswith(_SKIP_HREF_SCHEMES):
                continue

            link_kind = resolve_link_kind(
                href,
                whatsapp_hosts=whatsapp_hosts,
                whatsapp_schemes=whatsapp_schemes,
            )
            metadata: dict = {"control_label": element.get("text") or href}
            if element.get("selector"):
                metadata["selector"] = element["selector"]
            if element.get("selector_source"):
                metadata["selector_source"] = element["selector_source"]
            if element.get("selector_unique") is not None:
                metadata["selector_unique"] = element["selector_unique"]
            signals: dict = {}

            if link_kind == "tel":
                if MAX_TEL_LINKS > 0 and tel_count >= MAX_TEL_LINKS:
                    continue
                tel_count += 1
                metadata["link_kind"] = "tel"
            elif link_kind == "whatsapp":
                if MAX_WHATSAPP_LINKS > 0 and wa_count >= MAX_WHATSAPP_LINKS:
                    continue
                wa_count += 1
                metadata["link_kind"] = "whatsapp"
            else:
                if MAX_GENERIC_LINKS > 0 and generic_count >= MAX_GENERIC_LINKS:
                    continue
                generic_count += 1
                from core.interaction.cta_placement import read_cta_placement

                placement_id = await read_cta_placement(link)
                element["placement_id"] = placement_id
                metadata["placement_id"] = placement_id
                text = str(element.get("text") or "")
                class_blob = " ".join(
                    [
                        str(element.get("class") or ""),
                        str(element.get("selector") or ""),
                        str(element.get("parent_container") or ""),
                    ]
                ).lower()
                href_low = href.lower()
                if (
                    href_low in {"#top", "#scroll-top", "#back-to-top"}
                    or (
                        href_low.startswith("#")
                        and any(
                            token in class_blob
                            for token in ("back-to-top", "scroll-top", "to-top", "totop")
                        )
                    )
                ):
                    metadata["interaction_kind"] = "click_to_top"
                elif _is_probable_logo_home(href, text, placement_id, class_blob):
                    metadata["nav_role"] = "logo_home"
                    signals["logo_home_heuristic"] = True
                elif element.get("has_image"):
                    metadata["link_kind"] = "image_click"
                else:
                    metadata["link_kind"] = "text_link"
                if placement_id == "hero_banner":
                    signals["placement"] = "hero_banner"

            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata=metadata,
                    discovery_source="link_collector",
                    classification_signals=signals,
                )
            )
        except Exception as exc:
            logger.debug("link_collector skip: %s", exc)
            continue

    return candidates

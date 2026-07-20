"""Collect image-link and image-button click candidates."""

from __future__ import annotations

import logging
from typing import Any, List

from core.interaction.discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

MAX_IMAGE_CLICKS = 8

IMAGE_LINK_SELECTOR = (
    'a:has(img[src]), button:has(img[src]), input[type="image"], '
    '[role="button"]:has(img[src]), [role="link"]:has(img[src])'
)


async def _visible_items(locator, limit: int) -> List[Any]:
    count = await locator.count()
    found: List[Any] = []
    for index in range(count):
        if len(found) >= limit:
            break
        item = locator.nth(index)
        try:
            if await item.is_visible():
                found.append(item)
        except Exception:
            continue
    return found


async def _element_snapshot(node) -> dict:
    try:
        from core.interaction.discovery.snapshot_attrs import (
            SNAPSHOT_ATTRS_FN_JS,
            merge_attrs_into_element,
        )

        raw = await node.evaluate(
            """(el) => {
"""
            + SNAPSHOT_ATTRS_FN_JS
            + """
                const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                const tag = (el.tagName || '').toLowerCase();
                const href = el.href || el.getAttribute('href') || '';
                const text = clean(el.innerText || el.textContent || '');
                const aria = clean(el.getAttribute('aria-label') || '');
                const img = el.querySelector && el.querySelector('img[src]');
                const imgAlt = img ? clean(img.getAttribute('alt') || '') : '';
                let selector = tag;
                if (el.id) selector += '#' + el.id;
                else if (el.className && typeof el.className === 'string') {
                    const cls = el.className.trim().split(/\\s+/).slice(0, 2).join('.');
                    if (cls) selector += '.' + cls;
                }
                const __aaAttrs = __aaCaptureAttrs(el);
                return {
                    tag,
                    text: text || aria || imgAlt,
                    href,
                    aria_label: aria || imgAlt,
                    selector,
                    has_image: Boolean(img),
                    id: __aaAttrs.id,
                    data_attrs: __aaAttrs.data_attrs,
                };
            }"""
        )
        return merge_attrs_into_element(raw if isinstance(raw, dict) else {})
    except Exception:
        return {"tag": "a", "text": "", "href": "", "selector": "a", "has_image": True}


async def collect_image_link_candidates(
    page,
    *,
    page_url: str,
) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    _ = page_url
    candidates: List[RawInteractionCandidate] = []
    locator = page.locator(IMAGE_LINK_SELECTOR)
    items = await _visible_items(locator, MAX_IMAGE_CLICKS)

    for item in items:
        try:
            element = await _element_snapshot(item)
            if not element.get("has_image"):
                continue
            label = str(element.get("text") or element.get("aria_label") or "Image link").strip()
            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata={
                        "link_kind": "image_click",
                        "control_label": label,
                        "interaction_kind": "image_click",
                    },
                    discovery_source="image_link_collector",
                    classification_signals={"image_link": True},
                )
            )
        except Exception as exc:
            logger.debug("image_link_collector skip: %s", exc)
            continue

    return candidates

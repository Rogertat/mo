"""Collect site search interaction candidates."""

from __future__ import annotations

import logging
from typing import Any, List

from core.interaction.discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

MAX_SEARCH_CONTROLS = 3

SEARCH_SELECTOR = (
    "input[type='search'], input[name*='search' i], input[id*='search' i], "
    "[role='searchbox'], form[role='search'] input"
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


async def collect_search_candidates(page, *, page_url: str) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    _ = page_url
    candidates: List[RawInteractionCandidate] = []
    locator = page.locator(SEARCH_SELECTOR)
    items = await _visible_items(locator, MAX_SEARCH_CONTROLS)

    for index, control in enumerate(items):
        try:
            from core.interaction.discovery.snapshot_attrs import (
                SNAPSHOT_ATTRS_FN_JS,
                merge_attrs_into_element,
            )

            element = await control.evaluate(
                """(el, idx) => {
"""
                + SNAPSHOT_ATTRS_FN_JS
                + """
                    const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                    const name = clean(el.getAttribute('name') || el.id || '');
                    const placeholder = clean(el.getAttribute('placeholder') || '');
                    let selector = el.tagName.toLowerCase();
                    if (el.id) selector += '#' + el.id;
                    const __aaAttrs = __aaCaptureAttrs(el);
                    return {
                        tag: (el.tagName || '').toLowerCase(),
                        text: placeholder || name || ('search-' + idx),
                        selector: selector,
                        placeholder: placeholder,
                        id: __aaAttrs.id,
                        data_attrs: __aaAttrs.data_attrs,
                    };
                }""",
                index,
            )
            element = merge_attrs_into_element(element if isinstance(element, dict) else {})
            meta = {
                "interaction_kind": "search",
                "control_label": element.get("text") or f"search-{index}",
            }
            if element.get("id"):
                meta["id"] = element["id"]
            if element.get("data_attrs"):
                meta["data_attrs"] = element["data_attrs"]
            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata=meta,
                    discovery_source="search_collector",
                )
            )
        except Exception as exc:
            logger.debug("search_collector skip: %s", exc)
            continue

    return candidates

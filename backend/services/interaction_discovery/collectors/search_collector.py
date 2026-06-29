"""Collect site search interaction candidates."""

from __future__ import annotations

import logging
from typing import Any, List

from services.interaction_discovery.models import RawInteractionCandidate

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
            element = await control.evaluate(
                """(el, idx) => {
                    const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                    const name = clean(el.getAttribute('name') || el.id || '');
                    const placeholder = clean(el.getAttribute('placeholder') || '');
                    let selector = el.tagName.toLowerCase();
                    if (el.id) selector += '#' + el.id;
                    return {
                        tag: (el.tagName || '').toLowerCase(),
                        text: placeholder || name || ('search-' + idx),
                        selector: selector,
                        placeholder: placeholder,
                    };
                }""",
                index,
            )
            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata={
                        "interaction_kind": "search",
                        "control_label": element.get("text") or f"search-{index}",
                    },
                    discovery_source="search_collector",
                )
            )
        except Exception as exc:
            logger.debug("search_collector skip: %s", exc)
            continue

    return candidates

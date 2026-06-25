"""Collect form interaction candidates."""

from __future__ import annotations

import logging
from typing import Any, List

from services.interaction_discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

MAX_FORMS = 5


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


async def collect_form_candidates(page, *, page_url: str) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    _ = page_url
    candidates: List[RawInteractionCandidate] = []
    locator = page.locator("form")
    forms = await _visible_items(locator, MAX_FORMS)

    for index, form in enumerate(forms):
        try:
            element = await form.evaluate(
                """(el, idx) => {
                    const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                    const name = clean(el.getAttribute('name') || el.id || '');
                    const action = el.action || el.getAttribute('action') || '';
                    const inputs = el.querySelectorAll('input, select, textarea').length;
                    let selector = 'form';
                    if (el.id) selector += '#' + el.id;
                    else if (name) selector += '[name=\"' + name + '\"]';
                    return {
                        tag: 'form',
                        text: name || ('form-' + idx),
                        selector: selector,
                        form_index: idx,
                        field_count: inputs,
                        action: action,
                    };
                }""",
                index,
            )
            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata={
                        "interaction_kind": "form",
                        "form_index": index,
                        "control_label": element.get("text") or f"form-{index}",
                    },
                    discovery_source="form_collector",
                )
            )
        except Exception as exc:
            logger.debug("form_collector skip: %s", exc)
            continue

    return candidates

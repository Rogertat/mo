"""Collect form interaction candidates."""

from __future__ import annotations

import logging
from typing import Any, List

from core.interaction.discovery.models import RawInteractionCandidate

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
            from core.interaction.discovery.snapshot_attrs import (
                SNAPSHOT_ATTRS_FN_JS,
                merge_attrs_into_element,
            )

            element = await form.evaluate(
                """(el, idx) => {
"""
                + SNAPSHOT_ATTRS_FN_JS
                + """
                    const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                    const name = clean(el.getAttribute('name') || el.id || '');
                    const action = el.action || el.getAttribute('action') || '';
                    const inputs = el.querySelectorAll('input, select, textarea').length;
                    let selector = 'form';
                    if (el.id) selector += '#' + el.id;
                    else if (name) selector += '[name=\"' + name + '\"]';
                    const __aaAttrs = __aaCaptureAttrs(el);
                    return {
                        tag: 'form',
                        text: name || ('form-' + idx),
                        selector: selector,
                        form_index: idx,
                        field_count: inputs,
                        action: action,
                        id: __aaAttrs.id,
                        data_attrs: __aaAttrs.data_attrs,
                    };
                }""",
                index,
            )
            element = merge_attrs_into_element(element if isinstance(element, dict) else {})
            meta = {
                "interaction_kind": "form",
                "form_index": index,
                "control_label": element.get("text") or f"form-{index}",
            }
            if element.get("id"):
                meta["id"] = element["id"]
            if element.get("data_attrs"):
                meta["data_attrs"] = element["data_attrs"]
            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata=meta,
                    discovery_source="form_collector",
                )
            )
        except Exception as exc:
            logger.debug("form_collector skip: %s", exc)
            continue

    return candidates

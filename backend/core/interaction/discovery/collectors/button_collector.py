"""Collect button-like interaction candidates from a Playwright page."""

from __future__ import annotations

import logging
from typing import Any, List

from core.constants.discovery import SITE_CTA_BUTTON_SELECTOR, interaction_discovery_limit
from core.interaction.cta_placement import read_cta_placement
from core.interaction.discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

MAX_BUTTONS = interaction_discovery_limit("BUTTONS", 200)

BUTTON_SELECTOR = (
    "button, input[type='button'], input[type='submit'], "
    "[role='button'], a.button, a.btn, [onclick], [data-action], "
    "[data-click], [data-track-click], [data-track], [data-adobe-id], "
    "[data-analytics-id], [data-tracking], [data-analytics], "
    f"{SITE_CTA_BUTTON_SELECTOR}"
)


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


async def _element_snapshot(button) -> dict:
    try:
        from core.interaction.discovery.snapshot_attrs import (
            SNAPSHOT_ATTRS_FN_JS,
            merge_attrs_into_element,
        )

        raw = await button.evaluate(
            """(el) => {
"""
            + SNAPSHOT_ATTRS_FN_JS
            + """
                const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                const text = clean(el.innerText || el.textContent || el.value || '');
                const aria = clean(el.getAttribute('aria-label') || '');
                const __aaAttrs = __aaCaptureAttrs(el);
                let selector = el.tagName.toLowerCase();
                if (__aaAttrs.id) selector += '#' + __aaAttrs.id;
                else {
                    const preferred = Object.keys(__aaAttrs.data_attrs || {});
                    if (preferred.length) {
                        const name = preferred[0];
                        const val = String(__aaAttrs.data_attrs[name]).replace(/\\\\/g, '\\\\\\\\').replace(/"/g, '\\\\"');
                        selector = selector + '[' + name + '="' + val + '"]';
                    } else if (el.className && typeof el.className === 'string') {
                        const cls = el.className.trim().split(/\\s+/).slice(0, 2).join('.');
                        if (cls) selector += '.' + cls;
                    }
                }
                const headingSelector = 'h1,h2,h3,h4,h5,h6';
                let nearestHeading = '';
                try {
                    const innerH = el.querySelector && el.querySelector(headingSelector);
                    if (innerH) {
                        nearestHeading = clean(innerH.innerText || innerH.textContent).slice(0, 120);
                    }
                    if (!nearestHeading) {
                        let cur = el.parentElement;
                        let depth = 0;
                        while (cur && depth < 8 && !nearestHeading) {
                            const h = cur.querySelector && cur.querySelector(headingSelector);
                            if (h) nearestHeading = clean(h.innerText || h.textContent).slice(0, 120);
                            cur = cur.parentElement;
                            depth++;
                        }
                    }
                } catch (e) {}
                const className = typeof el.className === 'string' ? el.className.trim() : '';
                const role = clean(el.getAttribute('role') || '');
                const inputType = clean(el.getAttribute('type') || '');
                const ariaHaspopup = clean(el.getAttribute('aria-haspopup') || '');
                let parentContainer = '';
                try {
                    if (el.closest('header, nav, [role="navigation"]')) parentContainer = 'header';
                    else if (el.closest('footer')) parentContainer = 'footer';
                    else if (el.closest('form')) parentContainer = 'form';
                    else if (el.closest('[class*="modal" i], [role="dialog"]')) parentContainer = 'modal';
                    else if (el.closest('[class*="card" i], article, [class*="product" i]')) parentContainer = 'card';
                    else if (el.closest('[class*="floating" i], [class*="fixed" i]')) parentContainer = 'floating_widget';
                } catch (e) {}
                return {
                    tag: (el.tagName || '').toLowerCase(),
                    text: text || aria,
                    href: el.href || '',
                    aria_label: aria,
                    selector: selector,
                    class: className,
                    role: role,
                    input_type: inputType,
                    aria_haspopup: ariaHaspopup,
                    nearest_heading: nearestHeading,
                    parent_container: parentContainer,
                    id: __aaAttrs.id,
                    data_attrs: __aaAttrs.data_attrs,
                };
            }"""
        )
        return merge_attrs_into_element(raw if isinstance(raw, dict) else {})
    except Exception:
        return {"tag": "button", "text": "", "selector": "button"}


async def collect_button_candidates(page, *, page_url: str) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    _ = page_url
    candidates: List[RawInteractionCandidate] = []
    locator = page.locator(BUTTON_SELECTOR)
    items = await _visible_items(locator, MAX_BUTTONS)

    for button in items:
        try:
            element = await _element_snapshot(button)
            from core.interaction.element_selector import stamp_live_selector_on_element

            # Unique CSS address before discovery_id hashing so identical siblings
            # (same tag/class/text) remain separate inventory rows.
            element = await stamp_live_selector_on_element(button, element)
            placement_id = await read_cta_placement(button)
            element["placement_id"] = placement_id
            metadata = {
                "control_label": element.get("text") or "",
                "placement_id": placement_id,
                "section_heading": element.get("nearest_heading") or "",
                "tag": element.get("tag") or "",
                "class": element.get("class") or "",
                "parent_container": element.get("parent_container") or "",
                "aria_haspopup": element.get("aria_haspopup") or "",
            }
            if element.get("id"):
                metadata["id"] = element["id"]
            if element.get("data_attrs"):
                metadata["data_attrs"] = element["data_attrs"]
            if element.get("selector"):
                metadata["selector"] = element["selector"]
            if element.get("selector_source"):
                metadata["selector_source"] = element["selector_source"]
            if element.get("selector_unique") is not None:
                metadata["selector_unique"] = element["selector_unique"]
            selector = str(element.get("selector") or "").lower()
            class_name = str(element.get("class") or "").lower()
            href = str(element.get("href") or "").lower()
            aria_haspopup = str(element.get("aria_haspopup") or "").lower()
            aria_label = str(element.get("aria_label") or "").lower()
            haystack = f"{selector} {class_name} {href}"
            from core.interaction.discovery.gtm_click_segregation import (
                class_has_dropdown_pattern,
                class_has_search_pattern,
            )

            if any(token in haystack for token in ("back-to-top", "scroll-top", "to-top", "totop")):
                metadata["interaction_kind"] = "click_to_top"
            elif (
                class_has_dropdown_pattern(class_name)
                or class_has_dropdown_pattern(selector)
                or aria_haspopup in {"true", "menu", "listbox"}
            ):
                metadata["interaction_kind"] = "hover_dropdown"
            elif class_has_search_pattern(class_name) or class_has_search_pattern(selector):
                metadata["interaction_kind"] = "search"
            elif "search" in aria_label and ("open" in aria_label or "toggle" in aria_label):
                # aria-label="Open search" / "Toggle search" without a search-* class.
                metadata["interaction_kind"] = "search"

            signals: dict = {}
            if placement_id == "hero_banner":
                signals["placement"] = "hero_banner"

            candidates.append(
                RawInteractionCandidate(
                    element=element,
                    element_metadata=metadata,
                    discovery_source="button_collector",
                    classification_signals=signals,
                )
            )
        except Exception as exc:
            logger.debug("button_collector skip: %s", exc)
            continue

    return candidates

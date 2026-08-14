"""Image link / image button click probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.interaction.probes.inventory_utils import (
    discovery_label,
    filter_inventory_for_link_kind,
    resolve_locator_from_discovery,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import live_click_control_label, restore_page_if_navigated
from core.interaction.discovery.collectors.image_link_collector import (
    IMAGE_LINK_SELECTOR,
    prepare_page_for_image_discovery,
)

logger = logging.getLogger(__name__)

# Leadership grids commonly have 4+ image cards; keep headroom beyond the old hard cap of 3.
MAX_IMAGE_CLICK_PROBES = 12

# Probe/config stubs that must never be used as AEP webInteraction.name attribution keys.
_GENERIC_IMAGE_LABELS = frozenset(
    {
        "image link",
        "image click",
        "image",
        "img",
        "logo",
    }
)


async def run_image_click_probe(
    page,
    *,
    audit_logger=None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    await prepare_page_for_image_discovery(page)

    scenarios: List[Dict[str, Any]] = []
    tested = 0
    matched_count = 0
    samples: List[Dict[str, Any]] = []

    inventory = list(interaction_inventory or [])
    candidates = filter_inventory_for_link_kind(inventory, "image_click", limit=MAX_IMAGE_CLICK_PROBES)
    method = "interaction_inventory"

    targets: List[Any] = []
    if candidates:
        for item in candidates:
            locator = await resolve_locator_from_discovery(page, item)
            if locator is not None:
                try:
                    if await locator.is_visible():
                        targets.append((locator, item))
                except Exception:
                    continue
    else:
        method = "dom_locator"
        locator = page.locator(IMAGE_LINK_SELECTOR)
        count = await locator.count()
        for index in range(min(count, MAX_IMAGE_CLICK_PROBES * 2)):
            control = locator.nth(index)
            try:
                if await control.is_visible():
                    targets.append((control, None))
            except Exception:
                continue

    for control, item in targets:
        if tested >= MAX_IMAGE_CLICK_PROBES:
            break
        matched_count += 1
        fallback = discovery_label(item, fallback="Image link") if item else "Image link"
        label = await live_click_control_label(control, fallback=fallback)
        # Never attribute AEP XDM against a generic stub — empty skips strict name matching.
        attribution_label = (
            "" if label.strip().lower() in _GENERIC_IMAGE_LABELS else label
        )
        section_heading = ""
        try:
            from core.interaction.cta_engine import read_cta_context_fields

            cta_ctx = await read_cta_context_fields(control)
            section_heading = str(cta_ctx.get("section_heading") or "").strip()
        except Exception:
            section_heading = ""
        if not section_heading and item:
            inv_meta = item.get("element_metadata") if isinstance(item.get("element_metadata"), dict) else {}
            section_heading = str(
                inv_meta.get("section_heading")
                or inv_meta.get("nearest_heading")
                or item.get("section_heading")
                or ""
            ).strip()
        if len(samples) < MAX_IMAGE_CLICK_PROBES:
            samples.append(
                {
                    "tag": "a",
                    "text": label,
                    "interaction_filter_key": "image_click",
                }
            )

        async def _click(target=control) -> None:
            try:
                await target.click(timeout=2500)
            except Exception:
                await target.click(timeout=2500, force=True)

        url_before = page.url
        try:
            from core.interaction.element_selector import stamp_live_selector_on_element

            element = await stamp_live_selector_on_element(
                control,
                {
                    "text": label,
                    "control_label": label,
                    "section_heading": section_heading,
                    "nearest_heading": section_heading,
                    "interaction_kind": "image_click",
                },
            )
            scenarios.append(
                await evaluate_probe_interaction(
                    page,
                    _click,
                    scenario_id="image_click_tracking",
                    scenario_title="Image Click Tracking",
                    interaction_filter_key="image_click",
                    element=element,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="image_click",
                    control_label=attribution_label,
                    evidence_lines=[f"Control: {label}", f"Method: {method}"],
                    audit_logger=audit_logger,
                    log_label=label,
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("image_click probe failed: %s", exc)
        finally:
            # image links navigate in the common case — restore so the remaining
            # candidates stay probeable (fix plan F5)
            await restore_page_if_navigated(page, url_before)

    if audit_logger:
        from core.interaction.crawl_logging import log_probe_crawl

        page_url = None
        try:
            page_url = page.url
        except Exception:
            pass
        log_probe_crawl(
            audit_logger,
            url=page_url,
            stage="interaction_probes",
            subtype_key="image_click",
            method=method,
            matched_count=matched_count,
            probed_count=tested,
            samples=samples,
        )

    return scenarios

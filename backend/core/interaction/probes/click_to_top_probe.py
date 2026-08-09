"""Back-to-top / scroll-to-top interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from util.inventory_utils import (
    discovery_label,
    filter_inventory_for_filter_key,
    resolve_locator_from_discovery,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_config import probe_config_for_project


LABEL_BACK_TO_TOP = "Back to top"

logger = logging.getLogger(__name__)

MAX_BACK_TO_TOP_PROBES = 2


async def _live_control_label(control, fallback: str = LABEL_BACK_TO_TOP) -> str:
    """Prefer aria-label / visible text so XDM name attribution matches alloy."""
    try:
        live = await control.evaluate(
            """(el) => {
              const pick = (v) => String(v || '').replace(/\\s+/g, ' ').trim();
              return (
                pick(el.getAttribute('aria-label'))
                || pick(el.getAttribute('title'))
                || pick(el.innerText)
                || pick(el.textContent)
                || ''
              );
            }"""
        )
        if str(live or "").strip():
            return str(live).strip()
    except Exception:
        pass
    return fallback


async def _config_click_to_top_targets(
    page,
    project_config: Optional[Dict[str, Any]] = None,
) -> List[Tuple[Any, Optional[Dict[str, Any]]]]:
    cfg = probe_config_for_project(project_config)
    targets: List[Tuple[Any, Optional[Dict[str, Any]]]] = []
    for entry in cfg["back_to_top_controls"]:
        selector = str(entry.get("selector") or "").strip()
        fallback_label = str(entry.get("label") or LABEL_BACK_TO_TOP).strip()
        if not selector:
            continue
        locator = page.locator(selector)
        count = await locator.count()
        for index in range(count):
            control = locator.nth(index)
            try:
                if await control.is_visible():
                    label = await _live_control_label(control, fallback_label)
                    targets.append(
                        (control, {"element": {"text": label, "control_label": label}})
                    )
            except Exception:
                continue
    return targets


async def run_click_to_top_probe(
    page,
    *,
    audit_logger=None,
    project_config: Optional[Dict[str, Any]] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenarios: List[Dict[str, Any]] = []
    tested = 0
    matched_count = 0
    matched_samples: List[Dict[str, Any]] = []

    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
        await page.wait_for_timeout(400)
    except Exception:
        pass

    inventory = list(interaction_inventory or [])
    candidates = filter_inventory_for_filter_key(
        inventory,
        "click_to_top",
        limit=MAX_BACK_TO_TOP_PROBES * 3,
    )
    method = "interaction_inventory"
    targets: List[Tuple[Any, Optional[Dict[str, Any]]]] = []

    if candidates:
        seen_ids: set[str] = set()
        for item in candidates:
            discovery_id = str(item.get("discovery_id") or "").strip()
            if discovery_id and discovery_id in seen_ids:
                continue
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            try:
                await locator.scroll_into_view_if_needed(timeout=3500)
                await page.wait_for_timeout(200)
                if await locator.is_visible():
                    targets.append((locator, item))
                    if discovery_id:
                        seen_ids.add(discovery_id)
            except Exception:
                continue

    if not targets:
        method = "dom_locator"
        targets = await _config_click_to_top_targets(page, project_config)

    for control, item in targets:
        if tested >= MAX_BACK_TO_TOP_PROBES:
            break
        fallback = discovery_label(item, fallback=LABEL_BACK_TO_TOP) if item else LABEL_BACK_TO_TOP
        label = await _live_control_label(control, fallback)
        matched_count += 1
        if len(matched_samples) < 3:
            matched_samples.append(
                {
                    "tag": "control",
                    "text": label,
                    "interaction_filter_key": "click_to_top",
                }
            )

        try:
            # Re-check visibility; back-to-top often hides until scrolled again —
            # skip quietly instead of failing after a Playwright click timeout.
            try:
                await control.evaluate(
                    "el => el.scrollIntoView({block: 'center', inline: 'nearest'})"
                )
            except Exception:
                pass
            await page.wait_for_timeout(200)
            try:
                if not await control.is_visible(timeout=1500):
                    continue
            except Exception:
                continue

            async def _click(target=control) -> None:
                # Prefer a short actionability wait, then force — overlays/sticky bars often
                # cover back-to-top without blocking alloy's click handler.
                try:
                    await target.click(timeout=2500)
                except Exception:
                    await target.click(timeout=2500, force=True)

            from core.interaction.element_selector import stamp_live_selector_on_element

            # Evidence/proof address for this control; deploy still uses family selector.
            element = await stamp_live_selector_on_element(
                control,
                {"text": label, "control_label": label},
            )
            scenarios.append(
                await evaluate_probe_interaction(
                    page,
                    _click,
                    scenario_id="click_to_top_tracking",
                    scenario_title="Click to Top Tracking",
                    interaction_filter_key="click_to_top",
                    element=element,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="click_to_top",
                    control_label=label,
                    evidence_lines=[f"Control: {label}", f"Method: {method}"],
                    audit_logger=audit_logger,
                    log_label=label,
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Click-to-top probe failed for %s: %s", label, exc)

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
            subtype_key="click_to_top",
            method=method,
            matched_count=matched_count,
            probed_count=tested,
            samples=matched_samples,
        )

    return scenarios

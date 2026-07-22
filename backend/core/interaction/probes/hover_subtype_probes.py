"""Hover subtype audit probes (tooltip, dropdown, animation, zoom)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from core.interaction.probes.inventory_utils import (
    discovery_label,
    discovery_selector,
    filter_inventory_for_filter_key,
    resolve_locator_from_discovery,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import ProbeTimer, log_probe_failure, scroll_control_into_view_if_needed

logger = logging.getLogger(__name__)

MAX_PER_SUBTYPE = 2
# Cap the number of hover *attempts* (each is the expensive part: scroll-into-view + hover, up to ~8s
# on an overlay-stalled element), NOT just successes. Without this, the DOM path below iterates EVERY
# element the broad selector matches (a/button/img/[class*=animate]…) and only stops when it collects
# MAX_PER_SUBTYPE *successful* hovers — so on a page where hovers are intercepted by an overlay and all
# time out, `tested` never advances and the loop runs the full match set. Seen live: lenovo.com had 166
# such elements behind a bluecoreOverlay (5s timeout each) → the AEP audit hung ~12–15 min in this stage
# and never reached the cta/form/search probes that follow. Bounding attempts keeps the hover phase to a
# few seconds even when nothing hovers cleanly, so it can no longer starve the later goal-interaction
# stages. (The inventory path is already bounded to MAX_PER_SUBTYPE*2 candidates.)
MAX_ATTEMPTS_PER_SUBTYPE = MAX_PER_SUBTYPE * 2

_HOVER_SUBTYPE_SELECTORS = {
    "hover_tooltip": (
        '[aria-describedby], [data-tooltip], [data-bs-toggle="tooltip"], [title]'
    ),
    "hover_dropdown": (
        '[aria-haspopup="true"], .dropdown-toggle, [data-hover], .dropdown > a, .dropdown > button'
    ),
    "hover_animation": (
        'a, button, [role="button"], img, [class*="animate"], [class*="transition"]'
    ),
    "hover_zoom": ('[class*="zoom"], [class*="magnify"], img, a:has(img)'),
}

_SCENARIO_IDS = {
    "hover_tooltip": "hover_tooltip_tracking",
    "hover_dropdown": "hover_dropdown_tracking",
    "hover_animation": "hover_animation_tracking",
    "hover_zoom": "hover_zoom_tracking",
}


async def _probe_hover_subtype_control(
    page,
    *,
    control,
    subtype_key: str,
    label: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    post_hover_check=None,
    selector: str = "",
) -> Dict[str, Any]:
    async def _hover(target=control) -> None:
        await scroll_control_into_view_if_needed(target, timeout=3000)
        await target.hover(timeout=5000)
        if post_hover_check:
            await post_hover_check(target)

    from core.interaction.element_selector import stamp_live_selector_on_element

    element = await stamp_live_selector_on_element(
        control,
        {"text": label, "control_label": label, "selector": selector},
    )
    return await evaluate_probe_interaction(
        page,
        _hover,
        scenario_id=_SCENARIO_IDS.get(subtype_key, "hover_interaction_tracking"),
        scenario_title=f"{subtype_key.replace('_', ' ').title()} Tracking",
        interaction_filter_key=subtype_key,
        element=element,
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        interaction_kind=subtype_key,
        control_label=label,
        evidence_lines=[f"Control: {label}", f"Subtype: {subtype_key}"],
        audit_logger=audit_logger,
        log_label=label,
    )


async def _run_from_inventory(
    page,
    inventory: List[Dict[str, Any]],
    subtype_key: str,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    candidates = filter_inventory_for_filter_key(inventory, subtype_key, limit=MAX_PER_SUBTYPE * 2)
    tested = 0
    attempts = 0

    for index, item in enumerate(candidates):
        if tested >= MAX_PER_SUBTYPE or attempts >= MAX_ATTEMPTS_PER_SUBTYPE:
            break
        timer = ProbeTimer()
        try:
            control = await resolve_locator_from_discovery(page, item)
            if control is None or not await control.is_visible():
                continue
            attempts += 1  # bound expensive hovers even if they all fail
            label = discovery_label(item, fallback=f"{subtype_key} #{index + 1}")
            post_check = _post_hover_check_for_subtype(subtype_key, item)
            scenarios.append(
                await _probe_hover_subtype_control(
                    page,
                    control=control,
                    subtype_key=subtype_key,
                    label=label,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    post_hover_check=post_check,
                    selector=discovery_selector(item),
                )
            )
            tested += 1
        except Exception as exc:
            log_probe_failure(
                audit_logger=audit_logger,
                stage=subtype_key,
                reason="",
                selector=discovery_selector(item),
                control_label=discovery_label(item, fallback=subtype_key),
                duration_ms=timer.elapsed_ms,
                exc=exc,
            )

    if audit_logger:
        from core.interaction.crawl_logging import inventory_samples, log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="hover_probe",
            subtype_key=subtype_key,
            method="interaction_inventory",
            matched_count=len(candidates),
            probed_count=tested,
            samples=inventory_samples(candidates),
        )
    return scenarios


async def _run_from_dom(
    page,
    subtype_key: str,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    selector = _HOVER_SUBTYPE_SELECTORS.get(subtype_key, "a, button")
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0
    attempts = 0

    for index in range(total):
        # Stop once we have enough successes OR we've spent our attempt budget — the latter is what
        # bounds the run when hovers keep timing out (overlay-stalled pages) and `tested` never advances.
        if tested >= MAX_PER_SUBTYPE or attempts >= MAX_ATTEMPTS_PER_SUBTYPE:
            break
        control = locator.nth(index)
        timer = ProbeTimer()
        try:
            if not await control.is_visible():
                continue
            attempts += 1  # a real hover (the ~8s cost) is about to run; this is what we bound
            label = (await control.inner_text() or "").strip() or f"{subtype_key} #{index + 1}"
            post_check = _post_hover_check_for_subtype(subtype_key, None)
            scenarios.append(
                await _probe_hover_subtype_control(
                    page,
                    control=control,
                    subtype_key=subtype_key,
                    label=label[:120],
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    post_hover_check=post_check,
                    selector=selector,
                )
            )
            tested += 1
        except Exception as exc:
            log_probe_failure(
                audit_logger=audit_logger,
                stage=subtype_key,
                reason="",
                selector=selector,
                control_label=f"{subtype_key} #{index + 1}",
                duration_ms=timer.elapsed_ms,
                exc=exc,
            )

    if audit_logger:
        from core.interaction.crawl_logging import log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="hover_probe",
            subtype_key=subtype_key,
            method="dom_locator",
            matched_count=total,
            probed_count=tested,
            extra={"selector": selector},
        )
    return scenarios


def _post_hover_check_for_subtype(subtype_key: str, item: Optional[Dict[str, Any]]):
    if subtype_key == "hover_tooltip":

        async def _check_tooltip(_control) -> None:
            return None

        return _check_tooltip
    if subtype_key == "hover_dropdown":

        async def _check_menu(_control) -> None:
            return None

        return _check_menu
    return None


async def run_hover_subtype_probes(
    page,
    *,
    subtype_keys: Optional[Set[str]] = None,
    audit_logger=None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    allowed = subtype_keys or {
        "hover_animation",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
    }
    inventory = list(interaction_inventory or [])
    scenarios: List[Dict[str, Any]] = []

    for subtype_key in sorted(allowed):
        key = str(subtype_key or "").strip().lower()
        if key not in _HOVER_SUBTYPE_SELECTORS:
            continue
        inv_scenarios = await _run_from_inventory(
            page,
            inventory,
            key,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        )
        if inv_scenarios:
            scenarios.extend(inv_scenarios)
            continue
        scenarios.extend(
            await _run_from_dom(
                page,
                key,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
        )
    return scenarios

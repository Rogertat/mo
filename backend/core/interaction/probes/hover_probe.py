"""Lightweight hover interaction probe."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.interaction.probes.inventory_utils import (
    discovery_label,
    discovery_selector,
    filter_inventory_for_hover,
    resolve_locator_from_discovery,
)
from core.interaction.probes.probe_common import (
    ProbeTimer,
    log_probe_failure,
    scroll_control_into_view_if_needed,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction

MAX_HOVER_PROBES = 3
# Bound hover ATTEMPTS, not just successes (see hover_subtype_probes.MAX_ATTEMPTS_PER_SUBTYPE). On an
# overlay-stalled / content-heavy page every hover times out (5s) and `tested` never advances, so without
# this the DOM loop would iterate the whole HOVER_SELECTOR match set (100+ elements) and hang the audit
# for minutes before the cta/form/search stages ever run (seen live: lenovo.com, homedepot.com).
MAX_HOVER_ATTEMPTS = MAX_HOVER_PROBES * 2

HOVER_SELECTOR = (
    "a[href]:not([href^='javascript:']), button, [role='button'], "
    "[role='link'], input[type='submit'], input[type='button']"
)

_SCENARIO_ID_BY_AUDIT_TYPE = {
    "gtm": "gtm_hover_tracking",
    "launch": "hover_interaction_tracking",
    "aep_websdk": "aep_hover_tracking",
}


async def _probe_hover_control(
    page,
    *,
    control,
    control_label: str,
    aria: str,
    scenario_id: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> Dict[str, Any]:
    async def _hover(target=control) -> None:
        await scroll_control_into_view_if_needed(target, timeout=3000)
        if not await target.is_enabled():
            raise RuntimeError("control is not enabled for hover")
        await target.hover(timeout=5000)

    from core.interaction.element_selector import stamp_live_selector_on_element

    element = await stamp_live_selector_on_element(
        control,
        {
            "text": control_label,
            "control_label": control_label,
            "aria_label": aria,
        },
    )
    return await evaluate_probe_interaction(
        page,
        _hover,
        scenario_id=scenario_id,
        scenario_title="Hover Interaction Tracking",
        interaction_filter_key="hover",
        element=element,
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        interaction_kind="hover",
        control_label=control_label,
        evidence_lines=[f"Control: {control_label}", "Interaction: hover"],
        audit_logger=audit_logger,
        log_label=control_label,
    )


async def _run_hover_from_inventory(
    page,
    inventory: List[Dict[str, Any]],
    *,
    scenario_id: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    candidates = filter_inventory_for_hover(inventory)
    tested = 0
    attempts = 0

    for index, item in enumerate(candidates):
        if tested >= MAX_HOVER_PROBES or attempts >= MAX_HOVER_ATTEMPTS:
            break
        timer = ProbeTimer()
        try:
            control = await resolve_locator_from_discovery(page, item)
            if control is None or not await control.is_visible():
                continue
            attempts += 1  # bound expensive hovers even if they all fail
            element = item.get("element") or {}
            label = discovery_label(item, fallback=f"control #{index + 1}")
            aria = str(element.get("aria_label") or "").strip()
            scenarios.append(
                await _probe_hover_control(
                    page,
                    control=control,
                    control_label=label,
                    aria=aria,
                    scenario_id=scenario_id,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                )
            )
            tested += 1
        except Exception as exc:
            log_probe_failure(
                audit_logger=audit_logger,
                stage="hover",
                reason="",
                selector=discovery_selector(item),
                control_label=discovery_label(item, fallback=f"control #{index + 1}"),
                duration_ms=timer.elapsed_ms,
                exc=exc,
            )
            continue

    if audit_logger:
        from core.interaction.crawl_logging import inventory_samples, log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="hover_probe",
            subtype_key="hover",
            method="interaction_inventory",
            matched_count=len(candidates),
            probed_count=tested,
            samples=inventory_samples(candidates),
        )
    return scenarios


async def _run_hover_from_dom(
    page,
    *,
    scenario_id: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(HOVER_SELECTOR)
    total = await locator.count()
    tested = 0
    attempts = 0

    for index in range(total):
        if tested >= MAX_HOVER_PROBES or attempts >= MAX_HOVER_ATTEMPTS:
            break
        control = locator.nth(index)
        timer = ProbeTimer()
        try:
            if not await control.is_visible():
                continue
            attempts += 1  # a real hover (the ~8s cost) is about to run; this is what we bound
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            title = (await control.get_attribute("title") or "").strip()
            control_label = label or aria or title or f"control #{index + 1}"
            if len(control_label) > 120:
                control_label = control_label[:117] + "..."

            scenarios.append(
                await _probe_hover_control(
                    page,
                    control=control,
                    control_label=control_label,
                    aria=aria,
                    scenario_id=scenario_id,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                )
            )
            tested += 1
        except Exception as exc:
            log_probe_failure(
                audit_logger=audit_logger,
                stage="hover",
                reason="",
                selector=HOVER_SELECTOR,
                control_label=f"control #{index + 1}",
                duration_ms=timer.elapsed_ms,
                exc=exc,
            )
            continue

    if audit_logger:
        from core.interaction.crawl_logging import log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="hover_probe",
            subtype_key="hover",
            method="dom_locator",
            matched_count=total,
            probed_count=tested,
            extra={"selector": HOVER_SELECTOR},
        )

    return scenarios


async def run_hover_probe(
    page,
    *,
    audit_logger=None,
    audit_type: Optional[str] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    try:
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_load_state("domcontentloaded", timeout=5000)
        await page.wait_for_timeout(200)
    except Exception:
        pass

    scenario_id = _SCENARIO_ID_BY_AUDIT_TYPE.get(str(audit_type or "").strip(), "hover_interaction_tracking")
    inventory = list(interaction_inventory or [])
    if inventory:
        candidates = filter_inventory_for_hover(inventory)
        scenarios = await _run_hover_from_inventory(
            page,
            inventory,
            scenario_id=scenario_id,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        )
        if scenarios:
            return scenarios
        if audit_logger and candidates:
            from core.interaction.crawl_logging import inventory_samples, log_probe_crawl

            log_probe_crawl(
                audit_logger,
                stage="hover_probe",
                subtype_key="hover",
                method="dom_locator_fallback",
                matched_count=len(candidates),
                probed_count=0,
                samples=inventory_samples(candidates),
                extra={"reason": "inventory_locators_not_visible"},
            )

    return await _run_hover_from_dom(
        page,
        scenario_id=scenario_id,
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        audit_logger=audit_logger,
    )

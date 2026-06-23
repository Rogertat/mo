"""Lightweight hover interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario

logger = logging.getLogger(__name__)

MAX_HOVER_PROBES = 3

HOVER_SELECTOR = (
    "a[href]:not([href^='javascript:']), button, [role='button'], "
    "[role='link'], input[type='submit'], input[type='button']"
)

_SCENARIO_ID_BY_AUDIT_TYPE = {
    "gtm": "gtm_hover_tracking",
    "launch": "hover_interaction_tracking",
    "aep_websdk": "aep_hover_tracking",
}


async def run_hover_probe(
    page,
    *,
    audit_logger=None,
    audit_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenario_id = _SCENARIO_ID_BY_AUDIT_TYPE.get(str(audit_type or "").strip(), "hover_interaction_tracking")
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(HOVER_SELECTOR)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_HOVER_PROBES:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            title = (await control.get_attribute("title") or "").strip()
            control_label = label or aria or title or f"control #{index + 1}"
            if len(control_label) > 120:
                control_label = control_label[:117] + "..."

            async def _hover(target=control) -> None:
                await target.scroll_into_view_if_needed(timeout=3000)
                await target.hover(timeout=3000)

            tracking_count = await count_tracking_during(page, _hover)
            evidence = [
                f"Control: {control_label}",
                f"Interaction: hover",
                f"Analytics events after hover: {tracking_count}",
            ]
            scenarios.append(
                build_probe_scenario(
                    scenario_id,
                    "Hover Interaction Tracking",
                    interaction_kind="hover",
                    control_label=control_label,
                    evidence=evidence,
                    tracking_count=tracking_count,
                )
            )
            tested += 1
            if audit_logger:
                audit_logger.info(f"Hover probe: {control_label} — tracking calls={tracking_count}")
        except Exception as exc:
            logger.debug("Hover probe failed: %s", exc)
            continue

    return scenarios

"""Lightweight hover interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction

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
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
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

            scenarios.append(
                await evaluate_probe_interaction(
                    page,
                    _hover,
                    scenario_id=scenario_id,
                    scenario_title="Hover Interaction Tracking",
                    interaction_filter_key="hover",
                    element={
                        "text": control_label,
                        "control_label": control_label,
                        "aria_label": aria,
                    },
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="hover",
                    control_label=control_label,
                    evidence_lines=[f"Control: {control_label}", "Interaction: hover"],
                    audit_logger=audit_logger,
                    log_label=control_label,
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Hover probe failed: %s", exc)
            continue

    return scenarios

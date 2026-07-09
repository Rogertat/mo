"""Dropdown / menu interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction

logger = logging.getLogger(__name__)

MAX_DROPDOWN_PROBES = 4

DROPDOWN_SELECTOR = (
    "[aria-expanded], [aria-haspopup='true'], [aria-haspopup='menu'], "
    "select, [role='combobox'], [role='menu'], [role='listbox'], "
    ".nav-dropdown-toggle, [class*='nav-dropdown'], [class*='dropdown-toggle']"
)


async def run_dropdown_probe(
    page,
    *,
    audit_logger=None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(DROPDOWN_SELECTOR)
    total = await locator.count()

    tested = 0
    for index in range(total):
        if tested >= MAX_DROPDOWN_PROBES:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} control"

            section_heading = ""
            try:
                from services.cta_tracking_engine import read_cta_context_fields

                cta_ctx = await read_cta_context_fields(control)
                section_heading = str(cta_ctx.get("section_heading") or "").strip()
            except Exception:
                section_heading = ""

            async def _interact(target=control, target_tag=tag) -> None:
                if target_tag == "select":
                    options = target.locator("option")
                    if await options.count() > 1:
                        value = await options.nth(1).get_attribute("value")
                        if value:
                            await target.select_option(value=value, timeout=3000)
                        else:
                            await target.click(timeout=3000)
                    else:
                        await target.click(timeout=3000)
                else:
                    await target.click(timeout=3000)

            expanded = await control.get_attribute("aria-expanded")
            scenarios.append(
                await evaluate_probe_interaction(
                    page,
                    _interact,
                    scenario_id="dropdown_menu_tracking",
                    scenario_title="Dropdown Menu Tracking",
                    interaction_filter_key="dropdown",
                    element={
                        "text": control_label,
                        "control_label": control_label,
                        "aria_label": aria,
                        "section_heading": section_heading,
                        "nearest_heading": section_heading,
                    },
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="dropdown",
                    control_label=control_label,
                    evidence_lines=[
                        f"Control: {control_label}",
                        f"Tag: {tag}",
                        f"aria-expanded: {expanded or 'n/a'}",
                    ],
                    audit_logger=audit_logger,
                    log_label=control_label,
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Dropdown probe failed: %s", exc)
            continue

    return scenarios

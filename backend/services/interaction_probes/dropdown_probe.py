"""Dropdown / menu interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario

logger = logging.getLogger(__name__)

MAX_DROPDOWN_PROBES = 4

DROPDOWN_SELECTOR = (
    "[aria-expanded], [aria-haspopup='true'], [aria-haspopup='menu'], "
    "select, [role='combobox'], [role='menu'], [role='listbox']"
)


async def run_dropdown_probe(
    page,
    *,
    audit_logger=None,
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

            async def _interact() -> None:
                if tag == "select":
                    options = control.locator("option")
                    if await options.count() > 1:
                        value = await options.nth(1).get_attribute("value")
                        if value:
                            await control.select_option(value=value, timeout=3000)
                        else:
                            await control.click(timeout=3000)
                    else:
                        await control.click(timeout=3000)
                else:
                    await control.click(timeout=3000)

            tracking_count = await count_tracking_during(page, _interact)
            expanded = await control.get_attribute("aria-expanded")
            evidence = [
                f"Control: {control_label}",
                f"Tag: {tag}",
                f"aria-expanded: {expanded or 'n/a'}",
                f"Analytics events after interaction: {tracking_count}",
            ]
            scenarios.append(
                build_probe_scenario(
                    "dropdown_menu_tracking",
                    "Dropdown Menu Tracking",
                    interaction_kind="dropdown",
                    control_label=control_label,
                    evidence=evidence,
                    tracking_count=tracking_count,
                )
            )
            tested += 1
            if audit_logger:
                audit_logger.info(f"Dropdown probe: {control_label} — tracking calls={tracking_count}")
        except Exception as exc:
            logger.debug("Dropdown probe failed: %s", exc)
            continue

    return scenarios

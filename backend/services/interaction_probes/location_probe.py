"""Location / branch-finder interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario
from services.interaction_probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_LOCATION_PROBES = 3


async def run_location_probe(
    page,
    *,
    audit_logger=None,
    project_config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    cfg = probe_config_for_project(project_config)
    scenarios: List[Dict[str, Any]] = []
    tested = 0

    for entry in cfg["location_controls"]:
        if tested >= MAX_LOCATION_PROBES:
            break
        selector = str(entry.get("selector") or "").strip()
        label = str(entry.get("label") or "Location control").strip()
        if not selector:
            continue
        locator = page.locator(selector)
        count = await locator.count()
        for index in range(count):
            if tested >= MAX_LOCATION_PROBES:
                break
            control = locator.nth(index)
            try:
                if not await control.is_visible():
                    continue

                async def _click() -> None:
                    await control.click(timeout=3000)

                tracking_count = await count_tracking_during(page, _click)
                evidence = [
                    f"Control: {label}",
                    f"Selector: {selector}",
                    f"Analytics events after click: {tracking_count}",
                ]
                scenarios.append(
                    build_probe_scenario(
                        "location_interaction_tracking",
                        "Location Interaction Tracking",
                        interaction_kind="location",
                        control_label=label,
                        evidence=evidence,
                        tracking_count=tracking_count,
                    )
                )
                tested += 1
                if audit_logger:
                    audit_logger.info(f"Location probe: {label} — tracking calls={tracking_count}")
            except Exception as exc:
                logger.debug("Location probe failed for %s: %s", selector, exc)
                continue

    return scenarios

"""Location / branch-finder interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.interaction_probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_LOCATION_PROBES = 3


async def run_location_probe(
    page,
    *,
    audit_logger=None,
    project_config: Optional[Dict[str, Any]] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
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

                async def _click(target=control) -> None:
                    await target.click(timeout=3000)

                scenarios.append(
                    await evaluate_probe_interaction(
                        page,
                        _click,
                        scenario_id="location_interaction_tracking",
                        scenario_title="Location Interaction Tracking",
                        interaction_filter_key="location",
                        element={"text": label, "control_label": label},
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        session=session,
                        interaction_kind="location",
                        control_label=label,
                        evidence_lines=[f"Control: {label}", f"Selector: {selector}"],
                        audit_logger=audit_logger,
                        log_label=label,
                    )
                )
                tested += 1
            except Exception as exc:
                logger.debug("Location probe failed for %s: %s", selector, exc)
                continue

    return scenarios

"""Back-to-top / scroll-to-top interaction probe."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.interaction_probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_BACK_TO_TOP_PROBES = 2


async def run_click_to_top_probe(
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
    matched_count = 0
    matched_samples: List[Dict[str, Any]] = []

    try:
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
    except Exception:
        pass

    for entry in cfg["back_to_top_controls"]:
        if tested >= MAX_BACK_TO_TOP_PROBES:
            break
        selector = str(entry.get("selector") or "").strip()
        label = str(entry.get("label") or "Back to top").strip()
        if not selector:
            continue
        locator = page.locator(selector)
        count = await locator.count()
        for index in range(count):
            if tested >= MAX_BACK_TO_TOP_PROBES:
                break
            control = locator.nth(index)
            try:
                if not await control.is_visible():
                    continue
                matched_count += 1
                if len(matched_samples) < 3:
                    matched_samples.append(
                        {
                            "tag": "control",
                            "selector": selector,
                            "text": label,
                            "interaction_filter_key": "click_to_top",
                        }
                    )

                async def _click(target=control) -> None:
                    await target.click(timeout=3000)

                scenarios.append(
                    await evaluate_probe_interaction(
                        page,
                        _click,
                        scenario_id="click_to_top_tracking",
                        scenario_title="Click to Top Tracking",
                        interaction_filter_key="click_to_top",
                        element={"text": label, "control_label": label},
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        session=session,
                        interaction_kind="click_to_top",
                        control_label=label,
                        evidence_lines=[f"Control: {label}", f"Selector: {selector}"],
                        audit_logger=audit_logger,
                        log_label=label,
                    )
                )
                tested += 1
            except Exception as exc:
                logger.debug("Click-to-top probe failed for %s: %s", selector, exc)
                continue

    if audit_logger:
        from services.interaction_crawl_logging import log_probe_crawl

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
            method="dom_locator",
            matched_count=matched_count,
            probed_count=tested,
            samples=matched_samples,
        )

    return scenarios

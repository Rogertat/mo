"""Click-to-phone and click-to-WhatsApp interaction probes."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.link_utils import resolve_link_kind
from services.interaction_probes.probe_common import build_probe_scenario
from services.interaction_probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_LINK_PROBES_PER_KIND = 3


async def _visible_link_candidates(page, selector: str, limit: int) -> List[Any]:
    locator = page.locator(selector)
    count = await locator.count()
    found: List[Any] = []
    for index in range(count):
        if len(found) >= limit:
            break
        item = locator.nth(index)
        try:
            if await item.is_visible():
                found.append(item)
        except Exception:
            continue
    return found


async def run_phone_whatsapp_probes(
    page,
    *,
    audit_logger=None,
    project_config: Optional[Dict[str, Any]] = None,
    run_phone: bool = True,
    run_whatsapp: bool = True,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    cfg = probe_config_for_project(project_config)
    whatsapp_hosts = tuple(str(h).lower() for h in cfg["whatsapp_hosts"])
    whatsapp_schemes = tuple(str(s).lower() for s in cfg["whatsapp_schemes"])
    scenarios: List[Dict[str, Any]] = []

    if run_phone:
        tel_links = await _visible_link_candidates(page, 'a[href^="tel:"], a[href*="tel:"]', MAX_LINK_PROBES_PER_KIND)
        for link in tel_links:
            try:
                href = str(await link.get_attribute("href") or "").strip()
                label = (await link.inner_text() or "").strip() or href
                if resolve_link_kind(href, whatsapp_hosts=whatsapp_hosts, whatsapp_schemes=whatsapp_schemes) != "tel":
                    continue

                async def _click_tel() -> None:
                    await link.click(timeout=3000)

                tracking_count = await count_tracking_during(page, _click_tel)
                evidence = [
                    f'Target Element: <a href="{href}">',
                    f"Control label: {label}",
                    f"Tracking calls after click: {tracking_count}",
                ]
                scenarios.append(
                    build_probe_scenario(
                        "click_to_phone_tracking",
                        "Click to Phone Tracking",
                        link_kind="tel",
                        control_label=label,
                        evidence=evidence,
                        tracking_count=tracking_count,
                    )
                )
                if audit_logger:
                    audit_logger.info(f"Phone link probe: {label} — tracking calls={tracking_count}")
            except Exception as exc:
                logger.debug("Phone link probe failed: %s", exc)
                continue

    if run_whatsapp:
        whatsapp_selector = (
            'a[href^="whatsapp:"], a[href*="wa.me"], a[href*="whatsapp.com"], '
            'a[href*="api.whatsapp.com"]'
        )
        wa_links = await _visible_link_candidates(page, whatsapp_selector, MAX_LINK_PROBES_PER_KIND)
        seen_whatsapp_hrefs: set[str] = set()
        for link in wa_links:
            try:
                href = str(await link.get_attribute("href") or "").strip()
                if href in seen_whatsapp_hrefs:
                    continue
                seen_whatsapp_hrefs.add(href)
                label = (await link.inner_text() or "").strip() or href
                if resolve_link_kind(href, whatsapp_hosts=whatsapp_hosts, whatsapp_schemes=whatsapp_schemes) != "whatsapp":
                    continue

                async def _click_wa() -> None:
                    await link.click(timeout=3000)

                tracking_count = await count_tracking_during(page, _click_wa)
                evidence = [
                    f'Target Element: <a href="{href}">',
                    f"Control label: {label}",
                    f"Tracking calls after click: {tracking_count}",
                ]
                scenarios.append(
                    build_probe_scenario(
                        "click_to_whatsapp_tracking",
                        "Click to WhatsApp Tracking",
                        link_kind="whatsapp",
                        control_label=label,
                        evidence=evidence,
                        tracking_count=tracking_count,
                    )
                )
                if audit_logger:
                    audit_logger.info(f"WhatsApp link probe: {label} — tracking calls={tracking_count}")
            except Exception as exc:
                logger.debug("WhatsApp link probe failed: %s", exc)
                continue

    await asyncio.sleep(0)
    return scenarios

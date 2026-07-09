"""Click-to-phone and click-to-WhatsApp interaction probes."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.inventory_utils import (
    discovery_href,
    discovery_label,
    filter_inventory_for_link_kind,
    resolve_locator_from_discovery,
)
from services.interaction_probes.link_utils import resolve_link_kind
from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.interaction_probes.probe_config import probe_config_for_project

logger = logging.getLogger(__name__)

MAX_LINK_PROBES_PER_KIND = 3

_FILTER_KEY_BY_LINK_KIND = {
    "tel": "click_phone",
    "whatsapp": "click_whatsapp",
}

_SCENARIO_BY_LINK_KIND = {
    "tel": ("click_to_phone_tracking", "Click to Phone Tracking"),
    "whatsapp": ("click_to_whatsapp_tracking", "Click to WhatsApp Tracking"),
}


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


async def _probe_link(
    page,
    *,
    link,
    href: str,
    label: str,
    link_kind: str,
    prescriptive_mode: bool,
    platform: str,
    session=None,
    audit_logger=None,
) -> Optional[Dict[str, Any]]:
    scenario_id, scenario_title = _SCENARIO_BY_LINK_KIND[link_kind]
    filter_key = _FILTER_KEY_BY_LINK_KIND[link_kind]

    section_heading = ""
    try:
        from services.cta_tracking_engine import read_cta_context_fields

        cta_ctx = await read_cta_context_fields(link)
        section_heading = str(cta_ctx.get("section_heading") or "").strip()
    except Exception:
        section_heading = ""

    async def _click() -> None:
        await link.click(timeout=3000)

    return await evaluate_probe_interaction(
        page,
        _click,
        scenario_id=scenario_id,
        scenario_title=scenario_title,
        interaction_filter_key=filter_key,
        element={
            "text": label,
            "href": href,
            "control_label": label,
            "section_heading": section_heading,
            "nearest_heading": section_heading,
        },
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        link_kind=link_kind,
        control_label=label,
        evidence_lines=[f'Target Element: <a href="{href}">', f"Control label: {label}"],
        audit_logger=audit_logger,
        log_label=label,
    )


async def _probe_links_from_inventory(
    page,
    inventory: List[Dict[str, Any]],
    *,
    link_kind: str,
    whatsapp_hosts: tuple,
    whatsapp_schemes: tuple,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    candidates = filter_inventory_for_link_kind(
        inventory,
        link_kind,
        limit=MAX_LINK_PROBES_PER_KIND,
    )
    probed = 0

    for item in candidates:
        if probed >= MAX_LINK_PROBES_PER_KIND:
            break
        try:
            href = discovery_href(item)
            if not href:
                continue
            if resolve_link_kind(href, whatsapp_hosts=whatsapp_hosts, whatsapp_schemes=whatsapp_schemes) != link_kind:
                continue
            link = await resolve_locator_from_discovery(page, item)
            if link is None or not await link.is_visible():
                continue
            label = discovery_label(item, fallback=href)
            scenario = await _probe_link(
                page,
                link=link,
                href=href,
                label=label,
                link_kind=link_kind,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
            if scenario:
                scenarios.append(scenario)
                probed += 1
        except Exception as exc:
            logger.debug("%s link probe failed (inventory): %s", link_kind, exc)

    if audit_logger:
        from services.interaction_crawl_logging import inventory_samples, log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="phone_whatsapp_probe",
            subtype_key="click_phone" if link_kind == "tel" else "click_whatsapp",
            method="interaction_inventory",
            matched_count=len(candidates),
            probed_count=probed,
            samples=inventory_samples(candidates),
        )
    return scenarios


async def _probe_phone_from_dom(
    page,
    *,
    whatsapp_hosts: tuple,
    whatsapp_schemes: tuple,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    tel_links = await _visible_link_candidates(
        page,
        'a[href^="tel:"], a[href*="tel:"], [href^="tel:"], [data-href^="tel:"]',
        MAX_LINK_PROBES_PER_KIND,
    )
    if audit_logger:
        from services.interaction_crawl_logging import log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="phone_whatsapp_probe",
            subtype_key="click_phone",
            method="dom_locator",
            matched_count=len(tel_links),
            extra={"selector": 'a[href^="tel:"], a[href*="tel:"]'},
        )
    for link in tel_links:
        try:
            href = str(await link.get_attribute("href") or await link.get_attribute("data-href") or "").strip()
            if not href:
                href = str(
                    await link.evaluate(
                        """(el) => String(el.href || el.getAttribute('href') || el.getAttribute('data-href') || '')"""
                    )
                    or ""
                ).strip()
            label = (await link.inner_text() or "").strip() or href
            if resolve_link_kind(href, whatsapp_hosts=whatsapp_hosts, whatsapp_schemes=whatsapp_schemes) != "tel":
                continue
            scenario = await _probe_link(
                page,
                link=link,
                href=href,
                label=label,
                link_kind="tel",
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
            if scenario:
                scenarios.append(scenario)
        except Exception as exc:
            logger.debug("Phone link probe failed: %s", exc)
    return scenarios


async def _probe_whatsapp_from_dom(
    page,
    *,
    whatsapp_hosts: tuple,
    whatsapp_schemes: tuple,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    whatsapp_selector = (
        'a[href^="whatsapp:"], a[href*="wa.me"], a[href*="whatsapp.com"], '
        'a[href*="api.whatsapp.com"], '
        '[class*="whatsapp" i], [aria-label*="whatsapp" i], [title*="whatsapp" i]'
    )
    wa_links = await _visible_link_candidates(page, whatsapp_selector, MAX_LINK_PROBES_PER_KIND)
    if audit_logger:
        from services.interaction_crawl_logging import log_probe_crawl

        log_probe_crawl(
            audit_logger,
            stage="phone_whatsapp_probe",
            subtype_key="click_whatsapp",
            method="dom_locator",
            matched_count=len(wa_links),
            extra={"selector": whatsapp_selector},
        )
    seen_whatsapp_hrefs: set[str] = set()
    for link in wa_links:
        try:
            href = str(await link.get_attribute("href") or "").strip()
            if not href:
                href = str(
                    await link.evaluate(
                        """(el) => {
                          const direct = String(el.href || el.getAttribute('href') || '');
                          if (direct) return direct;
                          const onclick = String(el.getAttribute('onclick') || '');
                          const m = onclick.match(/https?:\\/\\/[^'\"\\s]+/i);
                          return m ? m[0] : '';
                        }"""
                    )
                    or ""
                ).strip()
            if href in seen_whatsapp_hrefs:
                continue
            seen_whatsapp_hrefs.add(href or str(id(link)))
            label = (await link.inner_text() or "").strip() or (
                str(await link.get_attribute("aria-label") or "").strip()
            ) or href or "WhatsApp"
            link_kind_resolved = (
                resolve_link_kind(href, whatsapp_hosts=whatsapp_hosts, whatsapp_schemes=whatsapp_schemes)
                if href
                else "whatsapp"
            )
            if href and link_kind_resolved != "whatsapp":
                continue
            if not href and link_kind_resolved != "whatsapp":
                cls = str(await link.get_attribute("class") or "").lower()
                aria = str(await link.get_attribute("aria-label") or "").lower()
                if "whatsapp" not in f"{cls} {aria} {label}".lower():
                    continue
            scenario = await _probe_link(
                page,
                link=link,
                href=href or "whatsapp://widget",
                label=label,
                link_kind="whatsapp",
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
            if scenario:
                scenarios.append(scenario)
        except Exception as exc:
            logger.debug("WhatsApp link probe failed: %s", exc)
    return scenarios


async def run_phone_whatsapp_probes(
    page,
    *,
    audit_logger=None,
    project_config: Optional[Dict[str, Any]] = None,
    run_phone: bool = True,
    run_whatsapp: bool = True,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    cfg = probe_config_for_project(project_config)
    whatsapp_hosts = tuple(str(h).lower() for h in cfg["whatsapp_hosts"])
    whatsapp_schemes = tuple(str(s).lower() for s in cfg["whatsapp_schemes"])
    inventory = list(interaction_inventory or [])
    scenarios: List[Dict[str, Any]] = []

    if run_phone:
        if inventory:
            phone_scenarios = await _probe_links_from_inventory(
                page,
                inventory,
                link_kind="tel",
                whatsapp_hosts=whatsapp_hosts,
                whatsapp_schemes=whatsapp_schemes,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
            if phone_scenarios:
                scenarios.extend(phone_scenarios)
            else:
                scenarios.extend(
                    await _probe_phone_from_dom(
                        page,
                        whatsapp_hosts=whatsapp_hosts,
                        whatsapp_schemes=whatsapp_schemes,
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        session=session,
                        audit_logger=audit_logger,
                    )
                )
        else:
            scenarios.extend(
                await _probe_phone_from_dom(
                    page,
                    whatsapp_hosts=whatsapp_hosts,
                    whatsapp_schemes=whatsapp_schemes,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                )
            )

    if run_whatsapp:
        if inventory:
            wa_scenarios = await _probe_links_from_inventory(
                page,
                inventory,
                link_kind="whatsapp",
                whatsapp_hosts=whatsapp_hosts,
                whatsapp_schemes=whatsapp_schemes,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                session=session,
                audit_logger=audit_logger,
            )
            if wa_scenarios:
                scenarios.extend(wa_scenarios)
            else:
                scenarios.extend(
                    await _probe_whatsapp_from_dom(
                        page,
                        whatsapp_hosts=whatsapp_hosts,
                        whatsapp_schemes=whatsapp_schemes,
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        session=session,
                        audit_logger=audit_logger,
                    )
                )
        else:
            scenarios.extend(
                await _probe_whatsapp_from_dom(
                    page,
                    whatsapp_hosts=whatsapp_hosts,
                    whatsapp_schemes=whatsapp_schemes,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                )
            )

    await asyncio.sleep(0)
    return scenarios

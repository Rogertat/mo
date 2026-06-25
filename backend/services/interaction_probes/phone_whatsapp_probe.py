"""Click-to-phone and click-to-WhatsApp interaction probes."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import capture_tracking_during
from services.interaction_probes.link_utils import resolve_link_kind
from services.interaction_probes.probe_common import build_probe_scenario
from services.interaction_probes.probe_config import probe_config_for_project
from services.tracking_contract_comparator import (
    apply_comparison_to_scenario,
    build_observed_tracking,
    compare,
)
from services.tracking_contract_generator import TrackingContract, generate_contract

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


def _element_context(*, href: str, label: str) -> Dict[str, Any]:
    return {
        "text": label,
        "href": href,
        "control_label": label,
    }


def _build_prescriptive_scenario(
    *,
    scenario_id: str,
    scenario_title: str,
    link_kind: str,
    label: str,
    href: str,
    capture,
    expected: TrackingContract,
) -> Dict[str, Any]:
    observed = build_observed_tracking(
        beacons=[{"url": b.url, "post_data": b.post_data} for b in capture.beacons],
        datalayer_pushes=capture.datalayer_pushes,
    )
    result = compare(expected, observed)
    evidence = [
        f'Target Element: <a href="{href}">',
        f"Control label: {label}",
        f"Tracking calls after click: {capture.tracking_count}",
        f"Data layer pushes after click: {len(capture.datalayer_pushes)}",
        f"Prescriptive status: {result.status}",
    ]
    if result.gap_code:
        evidence.append(f"Gap code: {result.gap_code}")
    scenario = build_probe_scenario(
        scenario_id,
        scenario_title,
        link_kind=link_kind,
        control_label=label,
        evidence=evidence,
        tracking_count=capture.tracking_count,
        status=result.status,
    )
    return apply_comparison_to_scenario(
        scenario,
        expected=expected,
        result=result,
        prescriptive_mode=True,
    )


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

    async def _click() -> None:
        await link.click(timeout=3000)

    if prescriptive_mode:
        element = _element_context(href=href, label=label)
        expected = generate_contract(filter_key, platform, element, session=session)
        if expected is None:
            scenario = build_probe_scenario(
                scenario_id,
                scenario_title,
                link_kind=link_kind,
                control_label=label,
                evidence=[f'Target Element: <a href="{href}">', "No blueprint for prescriptive audit"],
                tracking_count=0,
                status="FAIL",
            )
            scenario["prescriptive_mode"] = True
            scenario["gap_code"] = "no_blueprint"
            scenario["interaction_filter_key"] = filter_key
            scenario["recommendation"] = "No tracking blueprint configured for this interaction subtype"
            return scenario

        capture = await capture_tracking_during(page, _click)
        scenario = _build_prescriptive_scenario(
            scenario_id=scenario_id,
            scenario_title=scenario_title,
            link_kind=link_kind,
            label=label,
            href=href,
            capture=capture,
            expected=expected,
        )
        if audit_logger:
            audit_logger.info(
                f"{scenario_title} prescriptive probe: {label} — "
                f"status={scenario['status']} gap={scenario.get('gap_code')}"
            )
        return scenario

    tracking_count = (await capture_tracking_during(page, _click)).tracking_count
    evidence = [
        f'Target Element: <a href="{href}">',
        f"Control label: {label}",
        f"Tracking calls after click: {tracking_count}",
    ]
    scenario = build_probe_scenario(
        scenario_id,
        scenario_title,
        link_kind=link_kind,
        control_label=label,
        evidence=evidence,
        tracking_count=tracking_count,
    )
    if audit_logger:
        audit_logger.info(f"{scenario_title} probe: {label} — tracking calls={tracking_count}")
    return scenario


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

                scenario = await _probe_link(
                    page,
                    link=link,
                    href=href,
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
                continue

    await asyncio.sleep(0)
    return scenarios

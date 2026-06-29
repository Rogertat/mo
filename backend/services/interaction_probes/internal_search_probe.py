"""Internal site search interaction probe (GTM, Launch, AEP)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.interaction_probes.probe_common import build_probe_scenario

logger = logging.getLogger(__name__)

AEP_TRACKING_PATH_MARKERS = ("/interact", "/ee/", "/ee")

SEARCH_SELECTORS = [
    "input[type='search']",
    "input[placeholder*='search' i]",
    "input[name*='search' i]",
    "input[id*='search' i]",
    "[role='search'] input",
]


async def _has_visible_search_control(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    if interaction_inventory:
        from services.interaction_probes.inventory_utils import (
            filter_inventory_for_search,
            resolve_locator_from_discovery,
        )

        for item in filter_inventory_for_search(interaction_inventory):
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            try:
                if await locator.is_visible(timeout=500):
                    return True
            except Exception:
                continue

    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=500):
                return True
        except Exception:
            continue
    return False


async def try_internal_search_on_locator(page, locator) -> bool:
    """Type into a resolved search control and press Enter."""
    try:
        if not await locator.is_visible(timeout=1000):
            return False
        await locator.scroll_into_view_if_needed(timeout=2000)
        await locator.click(timeout=1000)
        await locator.fill("test", timeout=2000)
        await page.wait_for_timeout(300)
        await locator.press("Enter", timeout=2000)
        await page.wait_for_timeout(2000)
        return True
    except Exception:
        return False


async def try_internal_search_from_inventory(
    page,
    inventory: Optional[List[Dict[str, Any]]],
) -> bool:
    if page is None or not inventory:
        return False

    from services.interaction_probes.inventory_utils import (
        filter_inventory_for_search,
        resolve_locator_from_discovery,
    )

    for item in filter_inventory_for_search(inventory):
        locator = await resolve_locator_from_discovery(page, item)
        if locator is None:
            continue
        if await try_internal_search_on_locator(page, locator):
            return True
    return False


async def try_internal_search(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """Find a search input, type a query, and press Enter. Returns True if attempted."""
    if page is None:
        return False

    if interaction_inventory and await try_internal_search_from_inventory(page, interaction_inventory):
        return True

    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await try_internal_search_on_locator(page, loc):
                return True
        except Exception:
            continue
    return False


def ga4_hit_looks_like_search(hit: Dict[str, Any]) -> bool:
    event_name = str(hit.get("eventName") or "").lower()
    if "search" in event_name:
        return True
    params = hit.get("parameters") or {}
    if not isinstance(params, dict):
        return False
    for key, value in params.items():
        key_lower = str(key).lower()
        if "search" in key_lower or key_lower.endswith("search_term") or key_lower.endswith("keyword"):
            return True
        val_lower = str(value or "").lower()
        if "search" in val_lower and ("term" in key_lower or "keyword" in key_lower):
            return True
    return False


def count_search_ga4_hits(ga4_hits: List[Dict[str, Any]], *, after_index: int = 0) -> int:
    return sum(
        1
        for hit in (ga4_hits or [])[after_index:]
        if isinstance(hit, dict) and ga4_hit_looks_like_search(hit)
    )


def _dig(d: Any, path: List[str]) -> Any:
    cur = d
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def aep_payload_looks_like_search(payload: Dict[str, Any]) -> bool:
    """True when an /ee or /interact payload contains search-shaped XDM."""
    events = payload.get("events")
    if not isinstance(events, list):
        return False
    for event in events:
        if not isinstance(event, dict):
            continue
        xdm = event.get("xdm")
        if not isinstance(xdm, dict):
            continue
        et = str(xdm.get("eventType") or "").lower()
        web_interaction = _dig(xdm, ["web", "webInteraction"])
        if "search" in et:
            return True
        if _dig(xdm, ["siteSearch"]) is not None:
            return True
        if isinstance(web_interaction, dict):
            name = str(web_interaction.get("name") or "").lower()
            url = str(web_interaction.get("URL") or web_interaction.get("url") or "").lower()
            if "search" in name or "search" in url or "q=" in url or "query=" in url:
                return True
    return False


def count_search_aep_ee_hits(payloads: List[Dict[str, Any]], *, after_index: int = 0) -> int:
    return sum(
        1
        for payload in (payloads or [])[after_index:]
        if isinstance(payload, dict) and aep_payload_looks_like_search(payload)
    )


def _is_aep_tracking_url(url: str) -> bool:
    return any(marker in str(url or "") for marker in AEP_TRACKING_PATH_MARKERS)


async def count_aep_search_hits_during(
    page,
    action: Callable,
    *,
    settle_seconds: float = 1.5,
) -> int:
    """Count search-shaped /ee or /interact payloads fired during an interaction."""
    payloads: List[Dict[str, Any]] = []

    async def on_response(response) -> None:
        url = str(getattr(response, "url", "") or "")
        if not _is_aep_tracking_url(url):
            return
        try:
            if str(getattr(response.request, "method", "") or "").upper() != "POST":
                return
            body = await response.body()
            if not body:
                return
            parsed = json.loads(body.decode("utf-8", errors="ignore"))
            if isinstance(parsed, dict):
                payloads.append(parsed)
        except Exception:
            return

    page.on("response", on_response)
    try:
        await action()
        await asyncio.sleep(settle_seconds)
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:
            pass
    return count_search_aep_ee_hits(payloads)


async def run_internal_search_probe(
    page,
    *,
    audit_logger=None,
    audit_type: Optional[str] = None,
    ga4_hits: Optional[List[Dict[str, Any]]] = None,
    ga4_hits_before: int = 0,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    audit = str(audit_type or "launch").strip().lower()
    attempted = False
    tracking_count = 0

    inventory = list(interaction_inventory or [])

    if audit_logger:
        from services.interaction_probes.inventory_utils import filter_inventory_for_search
        from services.interaction_crawl_logging import inventory_samples, log_probe_crawl

        search_items = filter_inventory_for_search(inventory) if inventory else []
        method = (
            "interaction_inventory"
            if search_items
            else "dom_locator"
        )
        log_probe_crawl(
            audit_logger,
            stage="internal_search",
            subtype_key="search",
            method=method,
            matched_count=len(search_items) if search_items else len(SEARCH_SELECTORS),
            samples=inventory_samples(search_items) if search_items else None,
            extra={
                "selectors": SEARCH_SELECTORS if not search_items else None,
                "audit_type": audit,
            },
        )

    if audit == "gtm" and ga4_hits is not None:
        attempted = await try_internal_search(page, interaction_inventory=inventory)
        tracking_count = count_search_ga4_hits(ga4_hits, after_index=int(ga4_hits_before or 0))
    elif audit == "aep_websdk":

        async def _search() -> None:
            nonlocal attempted
            attempted = await try_internal_search(page, interaction_inventory=inventory)

        tracking_count = await count_aep_search_hits_during(page, _search)
    else:

        async def _search() -> None:
            nonlocal attempted
            attempted = await try_internal_search(page, interaction_inventory=inventory)

        tracking_count = await count_tracking_during(page, _search)

    if not attempted:
        attempted = await _has_visible_search_control(page, interaction_inventory=inventory)

    if not attempted:
        if audit_logger:
            audit_logger.info("Internal search probe: no search control found on page")
        return []

    evidence = [
        "Search interaction attempted (query: test)",
        f"Search-related analytics events: {tracking_count}",
    ]

    if prescriptive_mode:

        async def _search() -> None:
            await try_internal_search(page, interaction_inventory=inventory)

        scenario = await evaluate_probe_interaction(
            page,
            _search,
            scenario_id="internal_search_tracking",
            scenario_title="Internal Search Tracking",
            interaction_filter_key="search",
            element={"text": "test", "control_label": "Site search"},
            prescriptive_mode=True,
            platform=platform,
            session=session,
            interaction_kind="search",
            control_label="Site search",
            evidence_lines=evidence,
            audit_logger=audit_logger,
            log_label="Site search",
        )
        return [scenario]

    status = "PASS" if tracking_count > 0 else "FAIL"
    recommendation = (
        "Internal search tracking is firing"
        if tracking_count > 0
        else (
            "Search interaction was attempted but no search analytics event was detected; "
            "ensure search triggers the correct GA4/Adobe/AEP event."
        )
    )
    scenario = build_probe_scenario(
        "internal_search_tracking",
        "Internal Search Tracking",
        interaction_kind="search",
        control_label="Site search",
        evidence=evidence,
        tracking_count=tracking_count,
        status=status,
    )
    scenario["recommendation"] = recommendation
    if audit_logger:
        audit_logger.info(
            f"Internal search probe: attempted={attempted}, tracking_count={tracking_count}"
        )
    return [scenario]

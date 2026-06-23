"""Internal site search interaction probe (GTM, Launch, AEP)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.interaction_probes.beacon_capture import count_tracking_during
from services.interaction_probes.probe_common import build_probe_scenario

logger = logging.getLogger(__name__)

SEARCH_SELECTORS = [
    "input[type='search']",
    "input[placeholder*='search' i]",
    "input[name*='search' i]",
    "input[id*='search' i]",
    "[role='search'] input",
]


async def _has_visible_search_control(page) -> bool:
    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=500):
                return True
        except Exception:
            continue
    return False


async def try_internal_search(page) -> bool:
    """Find a search input, type a query, and press Enter. Returns True if attempted."""
    if page is None:
        return False
    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if not await loc.is_visible(timeout=1000):
                continue
            await loc.scroll_into_view_if_needed(timeout=2000)
            await loc.click(timeout=1000)
            await loc.fill("test", timeout=2000)
            await page.wait_for_timeout(300)
            await loc.press("Enter", timeout=2000)
            await page.wait_for_timeout(2000)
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


async def run_internal_search_probe(
    page,
    *,
    audit_logger=None,
    audit_type: Optional[str] = None,
    ga4_hits: Optional[List[Dict[str, Any]]] = None,
    ga4_hits_before: int = 0,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    audit = str(audit_type or "launch").strip().lower()
    attempted = False
    tracking_count = 0

    if audit == "gtm" and ga4_hits is not None:
        attempted = await try_internal_search(page)
        tracking_count = count_search_ga4_hits(ga4_hits, after_index=int(ga4_hits_before or 0))
    else:

        async def _search() -> None:
            nonlocal attempted
            attempted = await try_internal_search(page)

        tracking_count = await count_tracking_during(page, _search)

    if not attempted:
        attempted = await _has_visible_search_control(page)

    if not attempted:
        if audit_logger:
            audit_logger.info("Internal search probe: no search control found on page")
        return []

    evidence = [
        "Search interaction attempted (query: test)",
        f"Search-related analytics events: {tracking_count}",
    ]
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

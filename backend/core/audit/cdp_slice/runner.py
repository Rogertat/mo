"""CDP/nodriver interaction slice: page_load, button_click, scroll for Launch/GTM/AEP."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.cdp_slice.beacon import (
    extract_payload_summary,
    pick_evidence_beacon,
)
from core.browser.nodriver_pool import NodriverBrowserPool
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)

logger = logging.getLogger(__name__)

CDP_SLICE_KEYS: Set[str] = {"page_load", "button_click", "scroll"}

PLATFORM_LABELS = {
    PLATFORM_LAUNCH: "Adobe Analytics",
    PLATFORM_GTM: "GTM/GA4",
    PLATFORM_AEP_WEBSDK: "AEP Web SDK",
}


def _max_buttons() -> int:
    try:
        return max(1, int(os.getenv("AUDIT_CDP_MAX_BUTTONS", "25")))
    except ValueError:
        return 25


def _beacon_wait_s() -> float:
    try:
        return max(1.0, float(os.getenv("AUDIT_CDP_BEACON_WAIT_SECONDS", "5")))
    except ValueError:
        return 5.0


def _payload_evidence(beacon: Optional[Dict[str, Any]]) -> List[str]:
    if not beacon:
        return []
    summary = extract_payload_summary(
        str(beacon.get("platform") or ""),
        str(beacon.get("url") or ""),
        str(beacon.get("body") or ""),
    )
    lines = [f"{k}={v}" for k, v in summary.items() if v not in ("", None)]
    url = str(beacon.get("url") or "")
    if url:
        lines.insert(0, f"url={url[:240]}")
    return lines[:8]


def _build_page_load_scenario(
    *,
    page_url: str,
    platform_id: str,
    beacon: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    label = PLATFORM_LABELS.get(platform_id, platform_id)
    if beacon:
        return {
            "scenario_id": f"cdp_{platform_id}_page_load",
            "scenario_title": f"{label} Page View",
            "status": "PASS",
            "interaction_filter_key": "page_load",
            "category": "Page Lifecycle",
            "source_url": page_url,
            "evidence": _payload_evidence(beacon),
            "details": f"{label} page view beacon observed via CDP/nodriver.",
            "ui_details": f"{label} page view detected.",
            "recommendation": "Page view tracking is firing correctly.",
            "element_metadata": {"engine": "nodriver_cdp"},
        }
    return {
        "scenario_id": f"cdp_{platform_id}_page_load",
        "scenario_title": f"{label} Page View",
        "status": "FAIL",
        "interaction_filter_key": "page_load",
        "category": "Page Lifecycle",
        "source_url": page_url,
        "evidence": [],
        "details": f"No {label} page view beacon observed after load (CDP/nodriver).",
        "ui_details": f"No {label} page view detected.",
        "recommendation": f"Ensure {label} page view fires on page load.",
        "element_metadata": {"engine": "nodriver_cdp"},
    }


def _build_button_scenario(
    *,
    page_url: str,
    platform_id: str,
    index: int,
    button: Dict[str, Any],
    beacon: Optional[Dict[str, Any]],
    click_ok: bool,
) -> Dict[str, Any]:
    label = PLATFORM_LABELS.get(platform_id, platform_id)
    name = str(button.get("text") or f"button-{index}")
    heading = str(button.get("heading") or "")
    meta = {
        "engine": "nodriver_cdp",
        "control_label": name,
        "text": name,
        "section_heading": heading,
        "tag": str(button.get("tag") or ""),
        "href": str(button.get("href") or ""),
    }
    if not click_ok:
        return {
            "scenario_id": f"cdp_{platform_id}_cta_{index}",
            "scenario_title": f"{label} Button Click - {name}",
            "status": "FAIL",
            "interaction_filter_key": "button_click",
            "category": "Click Interactions",
            "source_url": page_url,
            "evidence": [],
            "details": "Could not click control in CDP/nodriver audit browser.",
            "ui_details": f"Click failed for '{name}'.",
            "recommendation": "Ensure the control is visible and clickable.",
            "element_metadata": meta,
        }
    if beacon:
        return {
            "scenario_id": f"cdp_{platform_id}_cta_{index}",
            "scenario_title": f"{label} Button Click - {name}",
            "status": "PASS",
            "interaction_filter_key": "button_click",
            "category": "Click Interactions",
            "source_url": page_url,
            "evidence": _payload_evidence(beacon),
            "details": f"{label} beacon observed after clicking '{name}'.",
            "ui_details": f"Pass: '{name}' fired {label} tracking.",
            "recommendation": "CTA tracking is firing correctly.",
            "element_metadata": meta,
        }
    return {
        "scenario_id": f"cdp_{platform_id}_cta_{index}",
        "scenario_title": f"{label} Button Click - {name}",
        "status": "FAIL",
        "interaction_filter_key": "button_click",
        "category": "Click Interactions",
        "source_url": page_url,
        "evidence": [],
        "details": f"No {label} beacon observed after clicking '{name}' (CDP/nodriver).",
        "ui_details": f"Fail: '{name}' did not fire {label} tracking.",
        "recommendation": f"Attach {label} click tracking to this control.",
        "element_metadata": meta,
    }


def _build_scroll_scenario(
    *,
    page_url: str,
    platform_id: str,
    beacon: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    label = PLATFORM_LABELS.get(platform_id, platform_id)
    if beacon:
        return {
            "scenario_id": f"cdp_{platform_id}_scroll",
            "scenario_title": f"{label} Scroll Depth Tracking",
            "status": "PASS",
            "interaction_filter_key": "scroll",
            "category": "Scroll Interactions",
            "source_url": page_url,
            "evidence": _payload_evidence(beacon),
            "details": f"{label} scroll beacon observed via CDP/nodriver.",
            "ui_details": f"{label} scroll tracking detected.",
            "recommendation": "Scroll tracking is firing correctly.",
            "element_metadata": {"engine": "nodriver_cdp"},
        }
    return {
        "scenario_id": f"cdp_{platform_id}_scroll",
        "scenario_title": f"{label} Scroll Depth Tracking",
        "status": "FAIL",
        "interaction_filter_key": "scroll",
        "category": "Scroll Interactions",
        "source_url": page_url,
        "evidence": [],
        "details": f"No {label} scroll beacon observed while scrolling (CDP/nodriver).",
        "ui_details": f"No {label} scroll tracking detected.",
        "recommendation": f"Implement {label} scroll depth tracking.",
        "element_metadata": {"engine": "nodriver_cdp"},
    }


def scoped_cdp_keys(interaction_scope: Optional[List[str]]) -> Set[str]:
    if not interaction_scope:
        return set(CDP_SLICE_KEYS)
    wanted = {str(k).strip().lower() for k in interaction_scope if str(k).strip()}
    return wanted.intersection(CDP_SLICE_KEYS)


async def run_cdp_interaction_slice(
    url: str,
    platform_id: str,
    *,
    interaction_scope: Optional[List[str]] = None,
    audit_logger: Any = None,
) -> List[Dict[str, Any]]:
    """Run page_load / button_click / scroll via nodriver for one platform."""
    platform = normalize_platform_id(platform_id)
    keys = scoped_cdp_keys(interaction_scope)
    if not keys:
        return []

    pool = NodriverBrowserPool.get()
    lease = await pool.checkout()
    tab = None
    scenarios: List[Dict[str, Any]] = []
    try:
        browser = lease.browser
        tab = await browser.get("about:blank", new_tab=True)
        bucket: List[Dict[str, Any]] = []
        await cdp_runtime.attach_network(tab, bucket)
        await cdp_runtime.install_hooks(tab)
        await tab.get(url)
        await asyncio.sleep(1.5)
        await cdp_runtime.apply_consent(tab)
        await cdp_runtime.wait_for_platform_beacon(bucket, platform, _beacon_wait_s())
        await cdp_runtime.drain_hooks(tab, bucket)

        if "page_load" in keys:
            page_beacon = pick_evidence_beacon(bucket, platform, prefer="page_view")
            if page_beacon is None:
                page_beacon = pick_evidence_beacon(bucket, platform, prefer="any")
            scenarios.append(
                _build_page_load_scenario(page_url=url, platform_id=platform, beacon=page_beacon)
            )

        if "button_click" in keys:
            buttons = await cdp_runtime.discover_buttons(tab)
            host = (urlparse(url).hostname or "").lower()
            for index, button in enumerate(buttons[: _max_buttons()], start=1):
                before = len(bucket)
                selector = str(button.get("selector") or "")
                clicked = await cdp_runtime.click_selector(tab, selector)
                if clicked:
                    await cdp_runtime.wait_for_platform_beacon(
                        bucket, platform, _beacon_wait_s(), since=before
                    )
                    await cdp_runtime.drain_hooks(tab, bucket)
                click_beacon = None
                if clicked:
                    slice_beacons = bucket[before:]
                    click_beacon = pick_evidence_beacon(slice_beacons, platform, prefer="click")
                    if click_beacon is None:
                        click_beacon = pick_evidence_beacon(slice_beacons, platform, prefer="any")
                scenarios.append(
                    _build_button_scenario(
                        page_url=url,
                        platform_id=platform,
                        index=index,
                        button=button,
                        beacon=click_beacon,
                        click_ok=clicked,
                    )
                )
                current = await tab.evaluate("location.href")
                if isinstance(current, str):
                    cur_host = (urlparse(current).hostname or "").lower()
                    if cur_host == host and current.rstrip("/") != url.rstrip("/"):
                        await tab.get(url)
                        await asyncio.sleep(1.0)
                        await cdp_runtime.discover_buttons(tab)

        if "scroll" in keys:
            before_scroll = len(bucket)
            await cdp_runtime.bounded_scroll(tab)
            await cdp_runtime.wait_for_platform_beacon(
                bucket, platform, _beacon_wait_s(), since=before_scroll
            )
            await cdp_runtime.drain_hooks(tab, bucket)
            scroll_beacon = pick_evidence_beacon(bucket[before_scroll:], platform, prefer="scroll")
            scenarios.append(
                _build_scroll_scenario(
                    page_url=url,
                    platform_id=platform,
                    beacon=scroll_beacon,
                )
            )

        if audit_logger is not None:
            passed = len([s for s in scenarios if s.get("status") == "PASS"])
            failed = len([s for s in scenarios if s.get("status") == "FAIL"])
            audit_logger.info(
                f"CDP/nodriver slice ({platform}) on {url}: "
                f"{len(scenarios)} scenarios ({passed} pass / {failed} fail)"
            )
        return scenarios
    except Exception as exc:
        logger.exception("CDP interaction slice failed for %s (%s): %s", url, platform, exc)
        if audit_logger is not None:
            audit_logger.warning(f"CDP/nodriver slice failed for {url}: {exc}")
        return [
            {
                "scenario_id": f"cdp_{platform}_slice_error",
                "scenario_title": f"{PLATFORM_LABELS.get(platform, platform)} CDP slice error",
                "status": "FAIL",
                "interaction_filter_key": "page_load",
                "category": "Page Lifecycle",
                "source_url": url,
                "evidence": [str(exc)],
                "details": f"Nodriver CDP slice crashed: {exc}",
                "ui_details": "CDP/nodriver scan failed for this page.",
                "recommendation": "Check nodriver/Chrome install and retry.",
                "element_metadata": {"engine": "nodriver_cdp"},
            }
        ]
    finally:
        if tab is not None:
            await asyncio.gather(tab.close(), return_exceptions=True)
        await pool.checkin(lease)


def merge_cdp_slice_scenarios(
    existing: List[Dict[str, Any]],
    cdp_scenarios: List[Dict[str, Any]],
    *,
    replace_keys: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Replace Playwright rows for CDP keys with nodriver scenarios; keep all other rows."""
    keys = replace_keys or set(CDP_SLICE_KEYS)
    kept = [
        row
        for row in existing
        if str(row.get("interaction_filter_key") or "").strip().lower() not in keys
    ]
    return kept + list(cdp_scenarios or [])

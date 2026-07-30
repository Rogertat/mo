"""Signal-driven wait helpers for CDP runtime."""

from __future__ import annotations

from typing import Any, Dict, List

from core.audit.cdp_slice import runtime as cdp_runtime


async def wait_for_dom_ready(tab: Any, timeout_s: float = 5.0) -> bool:
    return await cdp_runtime.wait_for_dom_ready(tab, timeout_s=timeout_s)


async def wait_for_selector_state(tab: Any, selector: str, timeout_s: float = 5.0) -> bool:
    return await cdp_runtime.wait_for_selector(tab, selector, timeout_s=timeout_s)


async def wait_for_route_change(tab: Any, previous_url: str, timeout_s: float = 5.0) -> bool:
    return await cdp_runtime.wait_for_route_change(tab, previous_url, timeout_s=timeout_s)


async def wait_for_qualifying_beacon(
    bucket: List[Dict[str, Any]],
    platform_id: str,
    timeout_s: float,
    *,
    since: int = 0,
) -> bool:
    return await cdp_runtime.wait_for_platform_beacon(
        bucket,
        platform_id,
        timeout_s,
        since=since,
    )


async def wait_for_data_layer_predicate(tab: Any, expr: str, timeout_s: float = 5.0) -> bool:
    return await cdp_runtime.wait_for_js_predicate(tab, expr, timeout_s=timeout_s)

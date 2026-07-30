"""Signal-driven wait helpers for CDP runtime."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Dict, List, Optional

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


async def wait_for_network_quiet(
    bucket: List[Dict[str, Any]],
    *,
    quiet_window_s: float = 0.4,
    timeout_s: float = 5.0,
    since: int = 0,
    predicate: Optional[Callable[[Dict[str, Any]], bool]] = None,
) -> bool:
    """Wait until no new qualifying evidence arrives for ``quiet_window_s``.

    Requires at least one matching entry after ``since`` before quiet can succeed.
    Bounded by ``timeout_s`` — never uses unbounded sleep.
    """
    deadline = time.time() + max(0.2, float(timeout_s))
    quiet_for = max(0.05, float(quiet_window_s))
    last_seen = since
    last_change = time.time()
    saw_evidence = False

    def _matches(row: Dict[str, Any]) -> bool:
        if predicate is not None:
            return bool(predicate(row))
        return bool(row.get("platform"))

    while time.time() < deadline:
        grew = False
        for idx in range(last_seen, len(bucket)):
            row = bucket[idx]
            if isinstance(row, dict) and _matches(row):
                saw_evidence = True
                grew = True
                last_seen = idx + 1
                last_change = time.time()
        if saw_evidence and (time.time() - last_change) >= quiet_for:
            return True
        if not grew:
            await asyncio.sleep(0.05)
        else:
            await asyncio.sleep(0.02)
    return False

"""Phase 9 — per-page live aggregation cost stays O(1) as pages grow."""

from __future__ import annotations

import asyncio
import time

import pytest

from core.audit.scoring import LiveAuditRunState


def _page_scenarios(page_idx: int, n: int = 50) -> list:
    statuses = ["PASS", "WARN", "FAIL", "INFO"]
    scenarios = []
    for i in range(n):
        scenarios.append(
            {
                "scenario_id": "button_click_tracking" if i % 2 else "adobe_page_view",
                "scenario_title": f"Scenario {i}",
                "status": statuses[i % len(statuses)],
                "source_url": f"https://example.com/page/{page_idx}",
            }
        )
    return scenarios


@pytest.mark.unit
@pytest.mark.asyncio
async def test_large_audit_constant_page_cost():
    """300-page simulated accumulator updates: cost must not grow with page index."""
    state = LiveAuditRunState()
    page_times: list[float] = []
    heartbeat_lags: list[float] = []
    stop = asyncio.Event()

    async def heartbeat():
        last = time.perf_counter()
        while not stop.is_set():
            await asyncio.sleep(0.01)
            now = time.perf_counter()
            heartbeat_lags.append(now - last)
            last = now

    hb_task = asyncio.create_task(heartbeat())
    try:
        for page_idx in range(300):
            t0 = time.perf_counter()
            # Yield so the heartbeat can run — mirrors event-loop friendliness of
            # apply_url (CPU-bound but O(scenarios_on_page), not O(pages_so_far)).
            await asyncio.sleep(0)
            state.apply_url(
                f"https://example.com/page/{page_idx}",
                _page_scenarios(page_idx),
                total_urls=300,
            )
            page_times.append(time.perf_counter() - t0)
    finally:
        stop.set()
        await hb_task

    assert state.snapshot(total_urls=300)["completed_pages"] == 300

    early = sum(page_times[:50]) / 50.0
    late = sum(page_times[-50:]) / 50.0
    # Late pages must not be materially slower than early ones (no O(N) reload).
    # Allow generous absolute noise on Windows CI, but reject clear quadratic growth.
    assert late < early * 5 + 0.05, (
        f"per-page cost grew with page index: early_avg={early:.6f}s late_avg={late:.6f}s"
    )

    # Heartbeat should never starve for > 1s while pages complete.
    assert heartbeat_lags, "heartbeat never ran"
    assert max(heartbeat_lags) < 1.0, f"event loop starved {max(heartbeat_lags):.3f}s"

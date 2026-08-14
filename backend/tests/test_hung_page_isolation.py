"""Phase 10 — hung page is isolated; audit reaches a terminal state."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List

import pytest

from core.audit.cdp_slice.waits import (
    PageBudgetExceeded,
    page_budget_exceeded_scenarios,
    run_with_page_budget,
)


async def _fake_page_executor(url: str, *, hang_url: str, budget_s: float) -> Dict[str, Any]:
    """Stub page executor: hang_url never completes within budget."""

    async def _work() -> Dict[str, Any]:
        if url == hang_url:
            await asyncio.sleep(60)
            return {"success": True, "url": url, "scenario_results": []}
        await asyncio.sleep(0.01)
        return {
            "success": True,
            "url": url,
            "scenario_results": [
                {
                    "scenario_id": "adobe_page_view",
                    "scenario_title": "Adobe Page View",
                    "status": "PASS",
                    "source_url": url,
                }
            ],
        }

    try:
        return await run_with_page_budget(_work(), url=url, timeout_s=budget_s)
    except PageBudgetExceeded as exc:
        return {
            "success": False,
            "url": url,
            "error_type": "page_budget_exceeded",
            "error": str(exc),
            "scenario_results": page_budget_exceeded_scenarios(
                url, timeout_s=exc.timeout_s
            ),
        }


@pytest.mark.unit
@pytest.mark.asyncio
async def test_hung_page_isolation():
    urls = [
        "https://example.com/page/1",
        "https://example.com/hang",
        "https://example.com/page/3",
    ]
    hang_url = urls[1]
    budget_s = 0.15

    results: List[Dict[str, Any]] = []
    # Parallel like an audit batch — hung page must not block siblings forever.
    tasks = [
        asyncio.create_task(
            _fake_page_executor(u, hang_url=hang_url, budget_s=budget_s)
        )
        for u in urls
    ]
    done = await asyncio.wait_for(asyncio.gather(*tasks), timeout=5.0)
    results.extend(done)

    by_url = {r["url"]: r for r in results}
    assert by_url[urls[0]]["success"] is True
    assert by_url[urls[2]]["success"] is True

    hung = by_url[hang_url]
    assert hung["success"] is False
    assert hung["error_type"] == "page_budget_exceeded"
    scenarios = hung["scenario_results"]
    assert scenarios
    assert scenarios[0]["blocked_reason"] == "page_budget_exceeded"
    assert scenarios[0]["status"] == "WARN"
    assert "timed out before expected beacon" in scenarios[0]["evidence"][0]

    # Terminal: all three pages resolved (no infinite hang).
    assert len(results) == 3

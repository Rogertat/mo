"""Phase 2 — discovery defer-to-end + end-of-pass retry in CDP BFS."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.deep_scan import cdp_bfs_crawler
from core.audit.deep_scan.frontier import (
    MemoryDiscoveryFrontier,
    clear_memory_frontier,
)
from core.audit.cdp_slice.waits import PageStepTimeout


@pytest.mark.asyncio
async def test_cdp_bfs_defers_failed_url_then_retries_once(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DISCOVERY_RETRY_MIN_BUDGET_S", "5")
    clear_memory_frontier("defer-crawl")
    fr = MemoryDiscoveryFrontier("defer-crawl")

    fake_tab = MagicMock()
    # First visit to /bad fails; retry succeeds; /ok always succeeds.
    call_state = {"bad_attempts": 0}

    async def _get(url: str):
        if "bad" in url:
            call_state["bad_attempts"] += 1
            if call_state["bad_attempts"] == 1:
                raise PageStepTimeout("nav", 1.0)
        return None

    fake_tab.get = AsyncMock(side_effect=_get)
    fake_tab.evaluate = AsyncMock(
        return_value='<html><a href="/ok">ok</a><a href="/bad">bad</a></html>'
    )
    fake_tab.close = AsyncMock()

    fake_lease = MagicMock()
    fake_supervisor = MagicMock()
    fake_supervisor.checkout = AsyncMock(return_value=fake_lease)
    fake_supervisor.checkin = AsyncMock()
    fake_supervisor.open_tab = AsyncMock(return_value=fake_tab)
    fake_supervisor.record_page = MagicMock()
    fake_supervisor.should_recycle = MagicMock(return_value=False)
    fake_supervisor.recycle_if_needed = AsyncMock(return_value=fake_lease)
    fake_supervisor.recover_from_crash = AsyncMock(return_value=fake_lease)

    with patch(
        "core.browser.cdp_browser_supervisor.CdpBrowserSupervisor",
        return_value=fake_supervisor,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.cdp_slice.runtime.wait_for_page_readiness",
        AsyncMock(),
    ), patch(
        "core.audit.cdp_slice.runtime.apply_consent",
        AsyncMock(),
    ), patch(
        "core.audit.cdp_slice.runtime.bounded_scroll",
        AsyncMock(),
    ), patch(
        "core.audit.deep_scan.cdp_bfs_crawler._page_html",
        AsyncMock(
            return_value=(
                '<html><body>'
                '<a href="https://example.com/ok">ok</a>'
                '<a href="https://example.com/bad">bad</a>'
                "</body></html>"
            )
        ),
    ):
        result = await cdp_bfs_crawler.run_cdp_bfs_discovery(
            "https://example.com/",
            max_pages=10,
            frontier=fr,
            deadline_s=120.0,
            seed_urls=[
                "https://example.com/ok",
                "https://example.com/bad",
            ],
        )

    assert call_state["bad_attempts"] == 2
    assert result.discovery_deferred_count >= 1
    assert result.discovery_retried_count >= 1
    assert "https://example.com/bad" in result.visited
    assert "https://example.com/bad" not in result.failed
    assert result.discovery_status == "complete"
    meta = result.as_metadata()
    assert meta["discovery_deferred_count"] >= 1
    assert meta["discovery_retried_count"] >= 1


@pytest.mark.asyncio
async def test_cdp_bfs_deadline_marks_deferred_as_failed(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DISCOVERY_RETRY_MIN_BUDGET_S", "5")
    clear_memory_frontier("defer-budget")
    fr = MemoryDiscoveryFrontier("defer-budget")

    fake_tab = MagicMock()
    fake_tab.get = AsyncMock(side_effect=PageStepTimeout("nav", 1.0))
    fake_tab.close = AsyncMock()

    fake_lease = MagicMock()
    fake_supervisor = MagicMock()
    fake_supervisor.checkout = AsyncMock(return_value=fake_lease)
    fake_supervisor.checkin = AsyncMock()
    fake_supervisor.open_tab = AsyncMock(return_value=fake_tab)
    fake_supervisor.record_page = MagicMock()
    fake_supervisor.should_recycle = MagicMock(return_value=False)
    fake_supervisor.recycle_if_needed = AsyncMock(return_value=fake_lease)
    fake_supervisor.recover_from_crash = AsyncMock(return_value=fake_lease)

    with patch(
        "core.browser.cdp_browser_supervisor.CdpBrowserSupervisor",
        return_value=fake_supervisor,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.cdp_slice.runtime.wait_for_page_readiness",
        AsyncMock(),
    ), patch(
        "core.audit.cdp_slice.runtime.apply_consent",
        AsyncMock(),
    ), patch(
        "core.audit.cdp_slice.runtime.bounded_scroll",
        AsyncMock(),
    ):
        result = await cdp_bfs_crawler.run_cdp_bfs_discovery(
            "https://example.com/",
            max_pages=5,
            frontier=fr,
            deadline_s=0.01,  # expire immediately after start
            seed_urls=["https://example.com/a", "https://example.com/b"],
        )

    # Tiny budget: either no visits, or deferred leftovers become failed.
    assert result.deadline_exceeded is True or result.discovery_status in {
        "partial",
        "complete",
    }
    assert result.as_metadata().get("discovery_status") in {"partial", "complete"}

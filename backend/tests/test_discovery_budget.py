"""Phase 11 — discovery budget, cancel checks, reachability overall budget."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.crawler import CrawlResult, crawl_page
from core.audit.orchestrator import (
    ComprehensiveAuditService,
    _filter_deduped_urls_by_reachability,
)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_crawl_stops_at_deadline_returns_partial(monkeypatch):
    monkeypatch.setattr(
        "core.audit.crawler_cache.load_cached_urls", lambda host: None
    )
    monkeypatch.setattr(
        "core.audit.crawler._discover_sitemap_urls",
        AsyncMock(return_value=set()),
    )
    monkeypatch.setattr(
        "core.audit.crawler_cache.save_cached_urls", lambda *a, **k: None
    )

    async def slow_get(self, url, **kwargs):
        await asyncio.sleep(0.2)

        class _Resp:
            status = 200
            url = url

            async def text(self, errors="ignore"):
                # Many same-domain links so the BFS would continue without a budget.
                links = "".join(
                    f'<a href="/page/{i}">p{i}</a>' for i in range(40)
                )
                return f"<html><body>{links}</body></html>"

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        return _Resp()

    class _Session:
        def get(self, *a, **k):
            return slow_get(self, *a, **k)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(
        "core.audit.crawler.aiohttp.ClientSession", lambda **k: _Session()
    )
    monkeypatch.setattr(
        "core.audit.crawler.aiohttp.TCPConnector", lambda **k: MagicMock()
    )

    result = await crawl_page(
        "https://example.com/",
        max_links=500,
        discovery_budget_s=0.35,
    )
    assert isinstance(result, CrawlResult)
    assert result.discovery_truncated is True
    assert len(result) >= 1


@pytest.mark.unit
@pytest.mark.asyncio
async def test_crawl_checks_cancellation(monkeypatch):
    monkeypatch.setattr(
        "core.audit.crawler.load_cached_urls", lambda host: None
    )
    monkeypatch.setattr(
        "core.audit.crawler._discover_sitemap_urls",
        AsyncMock(return_value=set()),
    )
    monkeypatch.setattr(
        "core.audit.crawler.save_cached_urls", lambda *a, **k: None
    )

    session_id = "phase11-cancel"
    ComprehensiveAuditService._cancellation_flags[session_id] = True

    async def fast_get(self, url, **kwargs):
        class _Resp:
            status = 200
            url = url

            async def text(self, errors="ignore"):
                links = "".join(f'<a href="/p/{i}">x</a>' for i in range(30))
                return f"<html><body>{links}</body></html>"

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        return _Resp()

    class _Session:
        def get(self, *a, **k):
            return fast_get(self, *a, **k)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(
        "core.audit.crawler.aiohttp.ClientSession", lambda **k: _Session()
    )
    monkeypatch.setattr(
        "core.audit.crawler.aiohttp.TCPConnector", lambda **k: MagicMock()
    )

    try:
        result = await crawl_page(
            "https://example.com/",
            max_links=500,
            audit_session_id=session_id,
            discovery_budget_s=60,
        )
        assert result.cancelled is True
        assert result.discovery_truncated is True
    finally:
        ComprehensiveAuditService._cancellation_flags.pop(session_id, None)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_reachability_overall_budget(monkeypatch):
    monkeypatch.setenv("AUDIT_REACHABILITY_BUDGET_S", "1")
    urls = ["https://example.com/"] + [
        f"https://example.com/page/{i}" for i in range(20)
    ]
    logger = MagicMock()

    async def slow_reachable(client, url):
        await asyncio.sleep(0.3)
        return True

    monkeypatch.setattr(
        "core.audit.orchestrator._discovery_url_reachable",
        slow_reachable,
    )
    monkeypatch.setattr(
        "core.audit.orchestrator._discovery_path_soft_excluded",
        lambda u: False,
    )

    t0 = time.perf_counter()
    selected = await _filter_deduped_urls_by_reachability(urls, url_limit=15, audit_logger=logger)
    elapsed = time.perf_counter() - t0

    assert elapsed < 5.0, f"reachability did not honor overall budget ({elapsed:.2f}s)"
    assert selected[0] == urls[0]
    assert len(selected) == 15
    assert any(
        "budget expired" in str(c.args[0]).lower()
        for c in logger.warning.call_args_list
    )

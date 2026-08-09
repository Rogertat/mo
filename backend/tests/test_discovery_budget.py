"""Phase 11 — discovery budget, cancel checks, reachability overall budget."""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.audit.crawler import CrawlResult, crawl_page
from core.audit.orchestrator import (
    ComprehensiveAuditService,
    _filter_deduped_urls_by_reachability,
)


def _patch_aiohttp_session(monkeypatch, *, delay_s: float = 0.0, html_for_url=None):
    """Patch ClientSession so ``async with session.get(...)`` works in tests."""

    def default_html(url: str) -> str:
        links = "".join(f'<a href="/page/{i}">p{i}</a>' for i in range(40))
        return f"<html><body>{links}</body></html>"

    html_fn = html_for_url or default_html

    class _Resp:
        def __init__(self, url):
            self.status = 200
            self.url = url
            self._url = url

        async def text(self, errors="ignore"):
            return html_fn(self._url)

    class _GetCM:
        def __init__(self, url):
            self._url = url

        async def __aenter__(self):
            if delay_s:
                await asyncio.sleep(delay_s)
            return _Resp(self._url)

        async def __aexit__(self, *args):
            return False

    class _Session:
        def get(self, url, **kwargs):
            return _GetCM(url)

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
    def exploding_html(url: str) -> str:
        # Every page invents more unique children so the frontier never drains.
        import re

        m = re.search(r"/page/(\d+)", url)
        base = int(m.group(1)) if m else 0
        links = "".join(
            f'<a href="/page/{base * 50 + i + 1}">x</a>' for i in range(20)
        )
        return f"<html><body>{links}</body></html>"

    _patch_aiohttp_session(monkeypatch, delay_s=0.25, html_for_url=exploding_html)

    result = await crawl_page(
        "https://example.com/",
        max_links=50000,
        discovery_budget_s=0.4,
    )
    assert isinstance(result, CrawlResult)
    assert result.discovery_truncated is True
    assert len(result) >= 1
    assert len(result) < 50000


@pytest.mark.unit
@pytest.mark.asyncio
async def test_crawl_checks_cancellation(monkeypatch):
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
    _patch_aiohttp_session(monkeypatch, delay_s=0.0)

    session_id = "phase11-cancel"
    ComprehensiveAuditService._cancellation_flags[session_id] = True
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
        f"https://example.com/page/{i}" for i in range(40)
    ]
    logger = MagicMock()

    async def slow_reachable(client, url):
        await asyncio.sleep(0.5)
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
    selected = await _filter_deduped_urls_by_reachability(
        urls, url_limit=25, audit_logger=logger
    )
    elapsed = time.perf_counter() - t0

    assert elapsed < 5.0, f"reachability did not honor overall budget ({elapsed:.2f}s)"
    assert selected[0] == urls[0]
    assert len(selected) == 25
    warn_msgs = [str(c.args[0]).lower() for c in logger.warning.call_args_list]
    assert any("budget expired" in m for m in warn_msgs), warn_msgs

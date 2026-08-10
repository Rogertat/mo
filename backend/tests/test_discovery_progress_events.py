"""Phase 11 — discovery progress events and truncation transparency."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.audit.crawler import CrawlResult, crawl_page


def _patch_aiohttp_session(monkeypatch, *, delay_s: float = 0.0, html_for_url=None):
    def default_html(url: str) -> str:
        if url.rstrip("/") == "https://example.com":
            links = "".join(f'<a href="/page/{i}">p{i}</a>' for i in range(50))
            return f"<html><body>{links}</body></html>"
        return "<html><body>ok</body></html>"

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
async def test_discovery_progress_events_and_no_truncation(monkeypatch):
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
    _patch_aiohttp_session(monkeypatch)

    events = []

    async def on_progress(**kwargs):
        events.append(dict(kwargs))

    result = await crawl_page(
        "https://example.com/",
        max_links=60,
        discovery_budget_s=120,
        progress_callback=on_progress,
    )
    assert isinstance(result, CrawlResult)
    assert result.discovery_truncated is False
    assert len(result) >= 40
    assert len(events) >= 2
    assert any(e.get("found", 0) > 0 for e in events)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_discovery_progress_with_short_budget_flags_truncation(monkeypatch):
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

    def deep_html(url: str) -> str:
        import re

        m = re.search(r"/deep/(\d+)", url)
        base = int(m.group(1)) if m else 0
        links = "".join(
            f'<a href="/deep/{base * 40 + i + 1}">d</a>' for i in range(20)
        )
        return f"<html><body>{links}</body></html>"

    _patch_aiohttp_session(monkeypatch, delay_s=0.25, html_for_url=deep_html)

    events = []

    async def on_progress(**kwargs):
        events.append(dict(kwargs))

    result = await crawl_page(
        "https://example.com/",
        max_links=50000,
        discovery_budget_s=0.4,
        progress_callback=on_progress,
    )
    assert result.discovery_truncated is True
    assert len(result) < 50000
    assert len(events) >= 1
    assert any("Discovering URLs" in str(e.get("activity") or "") for e in events)

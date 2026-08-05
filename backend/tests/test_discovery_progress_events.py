"""Phase 11 — discovery progress events and truncation transparency."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.crawler import CrawlResult, crawl_page


@pytest.mark.unit
@pytest.mark.asyncio
async def test_discovery_progress_events_and_no_truncation(monkeypatch):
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

    # Fixture: seed page links to 50 unique pages; each leaf has no further links.
    pages = {f"https://example.com/page/{i}": i for i in range(50)}

    async def get(self, url, **kwargs):
        class _Resp:
            status = 200
            url = url

            async def text(self, errors="ignore"):
                if url.rstrip("/") == "https://example.com":
                    links = "".join(
                        f'<a href="/page/{i}">p{i}</a>' for i in range(50)
                    )
                    return f"<html><body>{links}</body></html>"
                return "<html><body>ok</body></html>"

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        return _Resp()

    class _Session:
        def get(self, *a, **k):
            return get(self, *a, **k)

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

    events = []

    async def on_progress(**kwargs):
        events.append(dict(kwargs))

    # Force progress on every emit by shrinking interval thresholds via monkeypatch
    # of the crawl loop constants — call progress_callback with force on done.
    result = await crawl_page(
        "https://example.com/",
        max_links=60,
        discovery_budget_s=120,
        progress_callback=on_progress,
    )
    assert isinstance(result, CrawlResult)
    assert result.discovery_truncated is False
    assert len(result) >= 40
    # Final force emit always runs; mid-crawl emits when N URLs found.
    assert len(events) >= 2
    assert any(e.get("found", 0) > 0 for e in events)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_discovery_progress_with_short_budget_flags_truncation(monkeypatch):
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

    async def slow_get(self, url, **kwargs):
        await asyncio.sleep(0.15)

        class _Resp:
            status = 200
            url = url

            async def text(self, errors="ignore"):
                links = "".join(f'<a href="/deep/{i}">d{i}</a>' for i in range(30))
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

    events = []

    async def on_progress(**kwargs):
        events.append(dict(kwargs))

    result = await crawl_page(
        "https://example.com/",
        max_links=500,
        discovery_budget_s=0.4,
        progress_callback=on_progress,
    )
    assert result.discovery_truncated is True
    assert len(events) >= 1
    assert any("Discovering URLs" in str(e.get("activity") or "") for e in events)

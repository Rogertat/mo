"""Capture analytics requests during a Playwright interaction."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Callable, List
from urllib.parse import urlparse

GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net", "google.com")
GA4_PATHS = ("/collect", "/g/collect", "/mp/collect")
AEP_TRACKING_PATH_MARKERS = ("/interact", "/ee/", "/ee")


def is_tracking_request(url: str) -> bool:
    if "/b/ss/" in url:
        return True
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        if any(marker in path for marker in AEP_TRACKING_PATH_MARKERS):
            return True
        if any(host.endswith(suffix) for suffix in GA4_HOST_SUFFIXES):
            if any(path.endswith(path_suffix) or path == path_suffix for path_suffix in GA4_PATHS):
                return True
    except Exception:
        return False
    return False


@asynccontextmanager
async def capture_tracking_requests(page):
    calls: List[str] = []

    def on_request(request) -> None:
        url = str(getattr(request, "url", "") or "")
        if is_tracking_request(url):
            calls.append(url)

    page.on("request", on_request)
    try:
        yield calls
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass


async def count_tracking_during(page, action: Callable, *, settle_seconds: float = 1.5) -> int:
    async with capture_tracking_requests(page) as calls:
        await action()
        await asyncio.sleep(settle_seconds)
    return len(calls)

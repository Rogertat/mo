"""Capture analytics requests during a Playwright interaction."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List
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


@dataclass
class CapturedBeacon:
    url: str
    post_data: str = ""


@dataclass
class CaptureResult:
    beacons: List[CapturedBeacon] = field(default_factory=list)
    datalayer_pushes: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def tracking_count(self) -> int:
        return len(self.beacons)


async def _read_datalayer_pushes(page) -> List[Dict[str, Any]]:
    try:
        await page.evaluate(
            "() => window.__healProofResyncLayers && window.__healProofResyncLayers()"
        )
        pushes = await page.evaluate("() => window.__healProofPushes || []")
    except Exception:
        return []
    if not isinstance(pushes, list):
        return []
    return [push for push in pushes if isinstance(push, dict)]


async def capture_tracking_during(
    page,
    action: Callable,
    *,
    settle_seconds: float = 1.5,
) -> CaptureResult:
    """Capture /b/ss/ beacons and new data layer pushes during an interaction."""
    before_pushes = await _read_datalayer_pushes(page)
    before_count = len(before_pushes)
    beacons: List[CapturedBeacon] = []

    def on_request(request) -> None:
        url = str(getattr(request, "url", "") or "")
        if not is_tracking_request(url):
            return
        post_data = ""
        try:
            if request.method and request.method.upper() == "POST":
                post_data = request.post_data or ""
        except Exception:
            post_data = ""
        beacons.append(CapturedBeacon(url=url, post_data=post_data))

    page.on("request", on_request)
    try:
        await action()
        await asyncio.sleep(settle_seconds)
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass

    after_pushes = await _read_datalayer_pushes(page)
    new_pushes = after_pushes[before_count:] if len(after_pushes) > before_count else []
    return CaptureResult(beacons=beacons, datalayer_pushes=new_pushes)


async def count_tracking_during(page, action: Callable, *, settle_seconds: float = 1.5) -> int:
    result = await capture_tracking_during(page, action, settle_seconds=settle_seconds)
    return result.tracking_count

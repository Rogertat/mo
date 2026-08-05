"""Nodriver Chromium pool for CDP-based audit interaction slices.

Each checkout owns a dedicated Chromium process / CDP WebSocket. Sharing one
browser across concurrent leases caused ``cannot call get() concurrently`` in
websockets (nodriver's background listener + another recv on the same socket).

Parallel audits stay parallel: N leases ⇒ N browsers (capped).
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from dataclasses import dataclass
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def nodriver_enabled() -> bool:
    engine = os.getenv("AUDIT_BROWSER_ENGINE", "playwright").strip().lower()
    return engine in ("nodriver", "cdp", "cdp-nodriver")


def _max_concurrent_browsers() -> int:
    raw = os.getenv("AUDIT_NODRIVER_MAX_BROWSERS", "6").strip()
    try:
        value = int(raw)
    except ValueError:
        value = 6
    return max(1, value)


def _headless_enabled() -> bool:
    return os.getenv("AUDIT_NODRIVER_HEADLESS", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


@dataclass
class NodriverBrowserLease:
    """Handle returned by checkout(); must be passed to checkin()."""

    browser: Any
    loop_id: int
    lease_id: int


class NodriverBrowserPool:
    """Dedicated nodriver Chromium per lease (isolated CDP WebSocket)."""

    _instance: Optional["NodriverBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._thread_lock = threading.Lock()
        self._next_lease_id = 1
        # lease_id -> browser (active leases)
        self._active: Dict[int, Any] = {}
        # Process-wide slot cap (works across event-loop threads).
        self._slots = threading.BoundedSemaphore(_max_concurrent_browsers())

    @classmethod
    def get(cls) -> "NodriverBrowserPool":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_for_tests(cls) -> None:
        """Drop the singleton (unit tests only)."""
        with cls._init_lock:
            cls._instance = None

    @staticmethod
    def _loop_id() -> int:
        return id(asyncio.get_running_loop())

    async def _launch_browser(self) -> Any:
        import nodriver as uc

        headless = _headless_enabled()
        browser = await uc.start(headless=headless)
        version = ""
        for attr in ("browser_version", "version", "product"):
            value = getattr(browser, attr, None)
            if value:
                version = str(value).strip()
                break
        if version:
            logger.info(
                "Nodriver audit pool: CDP engine active — launched Chromium "
                "(headless=%s, version=%s)",
                headless,
                version,
            )
        else:
            logger.info(
                "Nodriver audit pool: CDP engine active — launched Chromium (headless=%s)",
                headless,
            )
        return browser

    async def _teardown_browser(self, browser: Any) -> None:
        if browser is None:
            return
        await asyncio.gather(browser.aclose(), return_exceptions=True)
        process = getattr(browser, "_process", None)
        if process is not None and getattr(process, "returncode", None) is None:
            try:
                process.terminate()
            except Exception:
                pass
        await asyncio.sleep(0.05)

    async def checkout(self) -> NodriverBrowserLease:
        """Start a dedicated Chromium for this lease (blocks if at max browsers)."""
        loop_id = self._loop_id()
        # Acquire a process slot without blocking the event loop.
        await asyncio.to_thread(self._slots.acquire)
        browser: Any = None
        try:
            browser = await self._launch_browser()
            with self._thread_lock:
                lease_id = self._next_lease_id
                self._next_lease_id += 1
                self._active[lease_id] = browser
            return NodriverBrowserLease(
                browser=browser,
                loop_id=loop_id,
                lease_id=lease_id,
            )
        except Exception:
            if browser is not None:
                await self._teardown_browser(browser)
            self._slots.release()
            raise

    async def checkin(self, lease: Optional[NodriverBrowserLease]) -> None:
        """Close the lease's Chromium and free its concurrency slot."""
        if lease is None:
            return
        browser: Any = None
        with self._thread_lock:
            browser = self._active.pop(lease.lease_id, None)
        # Prefer the tracked browser; fall back to lease.browser if map missed.
        if browser is None:
            browser = lease.browser
        try:
            await self._teardown_browser(browser)
        finally:
            try:
                self._slots.release()
            except ValueError:
                # Already released or over-released — ignore.
                logger.warning(
                    "Nodriver pool: slot release ignored for lease_id=%s",
                    getattr(lease, "lease_id", None),
                )

    async def shutdown_all(self) -> None:
        with self._thread_lock:
            items = list(self._active.items())
            self._active.clear()
        for _, browser in items:
            await self._teardown_browser(browser)
            try:
                self._slots.release()
            except ValueError:
                pass

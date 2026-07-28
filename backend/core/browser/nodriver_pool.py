"""Nodriver Chromium pool for CDP-based audit interaction slices.

Mirrors the lifecycle intent of AuditBrowserPool (one browser per event loop)
without depending on Playwright.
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


@dataclass
class NodriverBrowserLease:
    browser: Any
    loop_id: int


@dataclass
class _LoopPoolEntry:
    browser: Any = None
    ref_count: int = 0
    async_lock: Optional[asyncio.Lock] = None


class NodriverBrowserPool:
    """Lazy nodriver Chromium per event loop with ref counting."""

    _instance: Optional["NodriverBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._thread_lock = threading.Lock()
        self._entries: Dict[int, _LoopPoolEntry] = {}

    @classmethod
    def get(cls) -> "NodriverBrowserPool":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @staticmethod
    def _loop_id() -> int:
        return id(asyncio.get_running_loop())

    def _get_or_create_entry(self, loop_id: int) -> _LoopPoolEntry:
        with self._thread_lock:
            entry = self._entries.get(loop_id)
            if entry is None:
                entry = _LoopPoolEntry(async_lock=asyncio.Lock())
                self._entries[loop_id] = entry
            return entry

    def _remove_entry(self, loop_id: int) -> Optional[_LoopPoolEntry]:
        with self._thread_lock:
            return self._entries.pop(loop_id, None)

    async def _teardown_entry(self, entry: _LoopPoolEntry) -> None:
        browser = entry.browser
        entry.browser = None
        entry.ref_count = 0
        if browser is None:
            return
        await asyncio.gather(browser.aclose(), return_exceptions=True)
        process = getattr(browser, "_process", None)
        if process is not None and getattr(process, "returncode", None) is None:
            try:
                process.terminate()
            except Exception:
                pass
        await asyncio.sleep(0.2)

    async def _ensure_browser(self, entry: _LoopPoolEntry) -> Any:
        if entry.browser is not None:
            return entry.browser
        import nodriver as uc

        headless = os.getenv("AUDIT_NODRIVER_HEADLESS", "true").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        entry.browser = await uc.start(headless=headless)
        logger.info("Nodriver audit pool: launched Chromium (headless=%s)", headless)
        return entry.browser

    async def checkout(self) -> NodriverBrowserLease:
        loop_id = self._loop_id()
        entry = self._get_or_create_entry(loop_id)
        assert entry.async_lock is not None
        async with entry.async_lock:
            browser = await self._ensure_browser(entry)
            entry.ref_count += 1
            return NodriverBrowserLease(browser=browser, loop_id=loop_id)

    async def checkin(self, lease: NodriverBrowserLease) -> None:
        entry = self._get_or_create_entry(lease.loop_id)
        assert entry.async_lock is not None
        async with entry.async_lock:
            entry.ref_count = max(0, entry.ref_count - 1)
            keep_warm = os.getenv("AUDIT_BROWSER_POOL_KEEP_WARM", "true").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
            if entry.ref_count == 0 and not keep_warm:
                await self._teardown_entry(entry)
                self._remove_entry(lease.loop_id)

    async def shutdown_all(self) -> None:
        with self._thread_lock:
            entries = list(self._entries.items())
            self._entries.clear()
        for _, entry in entries:
            await self._teardown_entry(entry)

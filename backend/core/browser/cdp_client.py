"""Internal CDP client facade over the current nodriver runtime."""

from __future__ import annotations

from typing import Any, Optional

from core.browser.nodriver_pool import NodriverBrowserLease, NodriverBrowserPool


class CdpClient:
    def __init__(self, pool: Optional[NodriverBrowserPool] = None) -> None:
        self.pool = pool or NodriverBrowserPool.get()

    async def open_browser(self) -> NodriverBrowserLease:
        return await self.pool.checkout()

    async def close_browser(self, lease: Optional[NodriverBrowserLease]) -> None:
        await self.pool.checkin(lease)

    async def new_tab(self, lease: NodriverBrowserLease, url: str = "about:blank") -> Any:
        return await lease.browser.get(url, new_tab=True)

"""Bounded host-local CDP browser supervisor facade."""

from __future__ import annotations

from core.browser.cdp_client import CdpClient
from core.browser.cdp_config import CdpConfig, load_cdp_config
from core.browser.nodriver_pool import NodriverBrowserLease


class CdpBrowserSupervisor:
    def __init__(self, *, config: CdpConfig | None = None) -> None:
        self.config = config or load_cdp_config()
        self.client = CdpClient()

    async def checkout(self) -> NodriverBrowserLease:
        return await self.client.open_browser()

    async def checkin(self, lease: NodriverBrowserLease | None) -> None:
        await self.client.close_browser(lease)

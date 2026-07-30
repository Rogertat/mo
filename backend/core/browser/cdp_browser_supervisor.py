"""Bounded host-local CDP browser supervisor (Phase 2 / E2-S2)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from core.browser.cdp_client import CdpClient
from core.browser.cdp_config import CdpConfig, load_cdp_config
from core.browser.cdp_health import browser_health_snapshot
from core.browser.nodriver_pool import NodriverBrowserLease

logger = logging.getLogger(__name__)


@dataclass
class SupervisorMetrics:
    checkouts: int = 0
    checkins: int = 0
    recycles: int = 0
    crashes: int = 0
    pages_opened: int = 0
    last_rss_mb: float = 0.0
    last_error: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "checkouts": self.checkouts,
            "checkins": self.checkins,
            "recycles": self.recycles,
            "crashes": self.crashes,
            "pages_opened": self.pages_opened,
            "last_rss_mb": self.last_rss_mb,
            "last_error": self.last_error,
        }


@dataclass
class _LeaseState:
    pages: int = 0
    opened_at: float = field(default_factory=time.time)
    recycled: bool = False


class CdpBrowserSupervisor:
    """Owns Chromium capacity for audit paths (slots, page/RSS recycle, metrics)."""

    def __init__(
        self,
        *,
        config: CdpConfig | None = None,
        client: CdpClient | None = None,
        rss_provider: Any = None,
    ) -> None:
        self.config = config or load_cdp_config()
        self.client = client or CdpClient()
        self.metrics = SupervisorMetrics()
        self._lease_state: Dict[int, _LeaseState] = {}
        self._rss_provider = rss_provider or _default_rss_mb

    async def checkout(self) -> NodriverBrowserLease:
        lease = await self.client.open_browser()
        self.metrics.checkouts += 1
        self._lease_state[int(lease.lease_id)] = _LeaseState()
        return lease

    async def checkin(self, lease: NodriverBrowserLease | None) -> None:
        if lease is None:
            return
        lease_id = int(getattr(lease, "lease_id", -1))
        self._lease_state.pop(lease_id, None)
        await self.client.close_browser(lease)
        self.metrics.checkins += 1

    async def open_tab(self, lease: NodriverBrowserLease, url: str = "about:blank") -> Any:
        tab = await self.client.new_tab(lease, url)
        # Count only real navigations toward recycle thresholds.
        if str(url or "").strip().lower() not in {"", "about:blank"}:
            self.record_page(lease)
            if self.should_recycle(lease):
                logger.info(
                    "CDP supervisor: recycle recommended for lease_id=%s pages=%s rss_mb=%.1f",
                    getattr(lease, "lease_id", None),
                    self._lease_state.get(int(lease.lease_id), _LeaseState()).pages,
                    self.metrics.last_rss_mb,
                )
        return tab

    def record_page(self, lease: NodriverBrowserLease) -> None:
        state = self._lease_state.setdefault(int(lease.lease_id), _LeaseState())
        state.pages += 1
        self.metrics.pages_opened += 1
        try:
            self.metrics.last_rss_mb = float(self._rss_provider() or 0.0)
        except Exception as exc:
            self.metrics.last_error = f"rss:{exc}"

    def should_recycle(self, lease: NodriverBrowserLease) -> bool:
        state = self._lease_state.get(int(lease.lease_id))
        if state is None:
            return False
        if state.pages >= int(self.config.browser_max_pages):
            return True
        if self.metrics.last_rss_mb >= float(self.config.browser_max_rss_mb):
            return True
        return False

    async def recycle_if_needed(self, lease: NodriverBrowserLease) -> NodriverBrowserLease:
        """Close and re-checkout when page/RSS thresholds are exceeded."""
        if not self.should_recycle(lease):
            return lease
        self.metrics.recycles += 1
        await self.checkin(lease)
        return await self.checkout()

    async def recover_from_crash(self, lease: Optional[NodriverBrowserLease], exc: BaseException) -> NodriverBrowserLease:
        self.metrics.crashes += 1
        self.metrics.last_error = str(exc)
        logger.warning("CDP supervisor crash recovery: %s", exc)
        try:
            await self.checkin(lease)
        except Exception:
            pass
        return await self.checkout()

    def health(self) -> Dict[str, Any]:
        active = len(self._lease_state)
        snap = browser_health_snapshot(
            active_leases=active,
            max_slots=int(self.config.browser_slots),
        )
        snap["metrics"] = self.metrics.as_dict()
        return snap


def _default_rss_mb() -> float:
    """Best-effort process RSS in MB; returns 0 when unavailable."""
    try:
        import os

        import psutil  # type: ignore

        proc = psutil.Process(os.getpid())
        return float(proc.memory_info().rss) / (1024.0 * 1024.0)
    except Exception:
        return 0.0

"""Unified CDP evidence collector (network + data-layer + screenshot metadata)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from core.browser.cdp_data_layer_collector import CdpDataLayerCollector
from core.browser.cdp_network_collector import CdpNetworkCollector
from core.browser.cdp_screenshot import capture_cdp_screenshot, resolve_screenshot_mode


@dataclass
class CdpEvidenceBundle:
    page_id: str = ""
    interaction_id: str = ""
    requests: List[Dict[str, Any]] = field(default_factory=list)
    data_layers: Dict[str, Any] = field(default_factory=dict)
    screenshot: Optional[Dict[str, Any]] = None
    errors: List[str] = field(default_factory=list)
    elapsed_ms: float = 0.0

    @property
    def request_count(self) -> int:
        return len(self.requests)

    @property
    def beacon_count(self) -> int:
        return len([r for r in self.requests if r.get("platform")])

    def as_dict(self) -> Dict[str, Any]:
        return {
            "page_id": self.page_id,
            "interaction_id": self.interaction_id,
            "requests": list(self.requests),
            "data_layers": dict(self.data_layers),
            "screenshot": self.screenshot,
            "errors": list(self.errors),
            "elapsed_ms": self.elapsed_ms,
            "beacon_count": self.beacon_count,
            "request_count": self.request_count,
        }


class CdpEvidenceCollector:
    """Attach before navigation; drain after interactions for complete evidence."""

    def __init__(
        self,
        *,
        page_id: str = "",
        interaction_id: str = "",
        namespaces: Optional[Sequence[str]] = None,
        bucket: Optional[List[Dict[str, Any]]] = None,
        scan_type: str = "",
        enable_screenshots: Optional[bool] = None,
    ) -> None:
        self.page_id = str(page_id or "")
        self.interaction_id = str(interaction_id or "")
        self.scan_type = str(scan_type or "")
        self.enable_screenshots = enable_screenshots
        self.network = CdpNetworkCollector(
            page_id=self.page_id,
            interaction_id=self.interaction_id,
            bucket=bucket,
        )
        self.data_layers = CdpDataLayerCollector(
            page_id=self.page_id,
            interaction_id=self.interaction_id,
            namespaces=namespaces,
        )
        self.errors: List[str] = []
        self._started_at = 0.0

    @property
    def bucket(self) -> List[Dict[str, Any]]:
        """Compatibility alias used by cdp_slice runners."""
        return self.network.requests

    async def attach(self, tab: Any) -> None:
        import time

        self._started_at = time.time()
        try:
            await self.network.attach(tab)
            await self.network.install_hooks(tab)
        except Exception as exc:
            self.errors.append(f"attach_failed:{exc}")
            raise

    async def drain(self, tab: Any) -> CdpEvidenceBundle:
        import time

        try:
            await self.network.drain_hooks(tab)
        except Exception as exc:
            self.errors.append(f"drain_hooks_failed:{exc}")
        layers: Dict[str, Any] = {}
        try:
            snap = await self.data_layers.read(tab)
            layers = dict(snap.get("layers") or {})
        except Exception as exc:
            self.errors.append(f"data_layer_failed:{exc}")

        screenshot = None
        mode = resolve_screenshot_mode(
            scan_type=self.scan_type,
            enable_screenshots=self.enable_screenshots,
        )
        # Collector drain is neutral on status; only capture when always-on.
        if mode == "always":
            try:
                screenshot = await capture_cdp_screenshot(tab, mode=mode, status="PASS")
            except Exception as exc:
                self.errors.append(f"screenshot_failed:{exc}")

        elapsed_ms = max(0.0, (time.time() - self._started_at) * 1000.0) if self._started_at else 0.0
        return CdpEvidenceBundle(
            page_id=self.page_id,
            interaction_id=self.interaction_id,
            requests=list(self.network.requests),
            data_layers=layers,
            screenshot=screenshot,
            errors=list(self.errors),
            elapsed_ms=elapsed_ms,
        )

    def summary(self) -> Dict[str, Any]:
        return {
            "network": self.network.summary(),
            "data_layers": self.data_layers.summary(),
            "errors": list(self.errors),
        }

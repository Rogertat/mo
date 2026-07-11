"""PlatformRegistry — resolve plugin bundles by canonical platform id (Step 2.2).

Concrete heal/proof/rollback wrappers land in Phases 2.3–2.5. Until then,
slots use ``_NotImplemented*`` stubs that satisfy Protocols and return
``status: not_implemented`` so callers can resolve plugins without changing
behavior (audit/heal keep existing if/else fallbacks).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from core.platform.capabilities import PlatformCapabilities, get_capabilities
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    require_platform_id,
)
from core.platform.interfaces import (
    IAuditAdapter,
    IDeployClient,
    IHealExecutor,
    IProofDriver,
    IPublishService,
    IRollback,
    IScanDetector,
)


class _NotImplementedAuditAdapter:
    def run(self, url: str, contract: Any, scope: Any) -> list:
        return []


class _NotImplementedScanDetector:
    def detect(self, page: Any) -> dict:
        return {}


class _NotImplementedDeployClient:
    def configure(self, credentials: dict) -> Any:
        return {"status": "not_implemented"}


class _NotImplementedHealExecutor:
    def execute(self, heal_rows: list, config: Any) -> dict:
        return {"status": "not_implemented", "created": [], "updated": []}


class _NotImplementedPublishService:
    def publish(self, manifest: dict, environment: str) -> dict:
        return {"status": "not_implemented", "environment": environment}


class _NotImplementedProofDriver:
    async def verify(self, url: str, expected_contract: Any) -> dict:
        return {"status": "not_implemented", "reason": "proof driver not wired"}


class _NotImplementedRollback:
    def revert(self, manifest: dict, scope: Any) -> dict:
        return {"status": "not_implemented", "skipped": True}


@dataclass
class PlatformPlugin:
    """Plugin bundle exposing platform interfaces (architecture §11)."""

    id: str
    audit: IAuditAdapter
    scan: IScanDetector
    deploy: IDeployClient
    heal: IHealExecutor
    publish: IPublishService
    proof: IProofDriver
    rollback: IRollback

    def capabilities(self) -> PlatformCapabilities:
        return get_capabilities(self.id)


def _stub_plugin(platform_id: str) -> PlatformPlugin:
    return PlatformPlugin(
        id=platform_id,
        audit=_NotImplementedAuditAdapter(),
        scan=_NotImplementedScanDetector(),
        deploy=_NotImplementedDeployClient(),
        heal=_NotImplementedHealExecutor(),
        publish=_NotImplementedPublishService(),
        proof=_NotImplementedProofDriver(),
        rollback=_NotImplementedRollback(),
    )


def _load_launch_plugin() -> PlatformPlugin:
    from core.platform.launch.heal_executor import LaunchHealExecutor
    from core.platform.launch.proof_driver import LaunchProofDriver
    from core.platform.launch.rollback_executor import LaunchRollback

    return PlatformPlugin(
        id=PLATFORM_LAUNCH,
        audit=_NotImplementedAuditAdapter(),
        scan=_NotImplementedScanDetector(),
        deploy=_NotImplementedDeployClient(),
        heal=LaunchHealExecutor(),
        publish=_NotImplementedPublishService(),
        proof=LaunchProofDriver(),
        rollback=LaunchRollback(),
    )


def _load_gtm_plugin() -> PlatformPlugin:
    from core.platform.gtm.heal_executor import GtmHealExecutor
    from core.platform.gtm.heal_proof_driver import GtmProofDriver
    from core.platform.gtm.rollback_executor import GtmRollback

    return PlatformPlugin(
        id=PLATFORM_GTM,
        audit=_NotImplementedAuditAdapter(),
        scan=_NotImplementedScanDetector(),
        deploy=_NotImplementedDeployClient(),
        heal=GtmHealExecutor(),
        publish=_NotImplementedPublishService(),
        proof=GtmProofDriver(),
        rollback=GtmRollback(),
    )


def _load_aep_plugin() -> PlatformPlugin:
    from core.platform.aep_websdk.heal_proof_driver import AepProofDriver
    from core.platform.aep_websdk.plugin_heal_executor import AepHealExecutor
    from core.platform.aep_websdk.rollback_executor import AepRollback

    return PlatformPlugin(
        id=PLATFORM_AEP_WEBSDK,
        audit=_NotImplementedAuditAdapter(),
        scan=_NotImplementedScanDetector(),
        deploy=_NotImplementedDeployClient(),
        heal=AepHealExecutor(),
        publish=_NotImplementedPublishService(),
        proof=AepProofDriver(),
        rollback=AepRollback(),
    )


_LOADERS = {
    PLATFORM_LAUNCH: _load_launch_plugin,
    PLATFORM_GTM: _load_gtm_plugin,
    PLATFORM_AEP_WEBSDK: _load_aep_plugin,
}

_CACHE: Dict[str, PlatformPlugin] = {}


class PlatformRegistry:
    """Resolve a platform plugin by id (aliases normalized via ``ids``)."""

    @staticmethod
    def get(platform_id: str) -> PlatformPlugin:
        pid = require_platform_id(platform_id)
        cached = _CACHE.get(pid)
        if cached is not None:
            return cached
        loader = _LOADERS[pid]
        plugin = loader()
        _CACHE[pid] = plugin
        return plugin

    @staticmethod
    def clear_cache() -> None:
        _CACHE.clear()

    @staticmethod
    def known_ids() -> tuple:
        return (PLATFORM_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK)

    @staticmethod
    def try_get(platform_id: str) -> Optional[PlatformPlugin]:
        """Like get(), but returns None for unknown ids instead of raising."""
        try:
            return PlatformRegistry.get(platform_id)
        except ValueError:
            return None

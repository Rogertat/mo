"""PlatformRegistry — resolve plugin bundles by canonical platform id (Step 2.2).

Wired slots (Step 2.3–2.8): heal, proof, rollback, audit, deploy, scan, publish.
Publish (Step 2.6 P3): real ``IPublishService`` wrappers delegate to existing
Launch/GTM/AEP publish helpers. Production heals still publish inside executors;
``HealOrchestrator`` defaults ``skip_publish=True`` so registry publish does not
double-publish. Opt-in via ``skip_publish=False`` + ``publish_context``.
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
    """Legacy stub retained for tests / unknown platforms."""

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
    from core.platform.launch.audit_adapter import LaunchAuditAdapter
    from core.platform.launch.deploy_client import LaunchDeployClient
    from core.platform.launch.heal_executor import LaunchHealExecutor
    from core.platform.launch.proof_driver import LaunchProofDriver
    from core.platform.launch.publish import LaunchPublishService
    from core.platform.launch.rollback_executor import LaunchRollback
    from core.platform.launch.scan_detector import LaunchScanDetector

    return PlatformPlugin(
        id=PLATFORM_LAUNCH,
        audit=LaunchAuditAdapter(),
        scan=LaunchScanDetector(),
        deploy=LaunchDeployClient(),
        heal=LaunchHealExecutor(),
        publish=LaunchPublishService(),
        proof=LaunchProofDriver(),
        rollback=LaunchRollback(),
    )


def _load_gtm_plugin() -> PlatformPlugin:
    from core.platform.gtm.audit_adapter import GtmAuditAdapter
    from core.platform.gtm.deploy_client import GtmDeployClient
    from core.platform.gtm.heal_executor import GtmHealExecutor
    from core.platform.gtm.heal_proof_driver import GtmProofDriver
    from core.platform.gtm.publish import GtmPublishService
    from core.platform.gtm.rollback_executor import GtmRollback
    from core.platform.gtm.scan_detector import GtmScanDetector

    return PlatformPlugin(
        id=PLATFORM_GTM,
        audit=GtmAuditAdapter(),
        scan=GtmScanDetector(),
        deploy=GtmDeployClient(),
        heal=GtmHealExecutor(),
        publish=GtmPublishService(),
        proof=GtmProofDriver(),
        rollback=GtmRollback(),
    )


def _load_aep_plugin() -> PlatformPlugin:
    from core.platform.aep_websdk.audit_adapter import AepAuditAdapter
    from core.platform.aep_websdk.deploy_client import AepDeployClient
    from core.platform.aep_websdk.heal_proof_driver import AepProofDriver
    from core.platform.aep_websdk.plugin_heal_executor import AepHealExecutor
    from core.platform.aep_websdk.publish import AepPublishService
    from core.platform.aep_websdk.rollback_executor import AepRollback
    from core.platform.aep_websdk.scan_detector import AepScanDetector

    return PlatformPlugin(
        id=PLATFORM_AEP_WEBSDK,
        audit=AepAuditAdapter(),
        scan=AepScanDetector(),
        deploy=AepDeployClient(),
        heal=AepHealExecutor(),
        publish=AepPublishService(),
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

"""platform package — registry, ids, plugin interfaces (Step 2)."""

from core.platform.capabilities import all_capabilities, get_capabilities, supports
from core.platform.ids import (
    CANONICAL_PLATFORM_IDS,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    PlatformId,
    normalize_platform_id,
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
from core.platform.registry import PlatformPlugin, PlatformRegistry

__all__ = [
    "CANONICAL_PLATFORM_IDS",
    "PLATFORM_AEP_WEBSDK",
    "PLATFORM_GTM",
    "PLATFORM_LAUNCH",
    "PlatformId",
    "PlatformPlugin",
    "PlatformRegistry",
    "IAuditAdapter",
    "IDeployClient",
    "IHealExecutor",
    "IProofDriver",
    "IPublishService",
    "IRollback",
    "IScanDetector",
    "all_capabilities",
    "get_capabilities",
    "normalize_platform_id",
    "require_platform_id",
    "supports",
]

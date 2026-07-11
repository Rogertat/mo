"""platform package — registry, ids, plugin interfaces (Step 2)."""

from core.platform.ids import (
    CANONICAL_PLATFORM_IDS,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    PlatformId,
    normalize_platform_id,
    require_platform_id,
)

__all__ = [
    "CANONICAL_PLATFORM_IDS",
    "PLATFORM_AEP_WEBSDK",
    "PLATFORM_GTM",
    "PLATFORM_LAUNCH",
    "PlatformId",
    "normalize_platform_id",
    "require_platform_id",
]

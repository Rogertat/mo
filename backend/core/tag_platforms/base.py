from typing import Protocol

from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH, normalize_platform_id
from core.tag_platforms.aep import AepPlatformSlice
from core.tag_platforms.gtm import GtmPlatformSlice
from core.tag_platforms.launch import LaunchPlatformSlice


class PlatformSlice(Protocol):
    def specs(self, scope): ...

    def is_tracking(self, url): ...


_SLICES = {
    PLATFORM_AEP_WEBSDK: AepPlatformSlice(),
    PLATFORM_LAUNCH: LaunchPlatformSlice(),
    PLATFORM_GTM: GtmPlatformSlice(),
}


def platform_slice(audit_type):
    return _SLICES[normalize_platform_id(audit_type)]

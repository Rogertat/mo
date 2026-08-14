import sys
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH, normalize_platform_id
from experiments.platforms.aep import AepPlatformSlice
from experiments.platforms.gtm import GtmPlatformSlice
from experiments.platforms.launch import LaunchPlatformSlice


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

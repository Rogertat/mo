from core.audit.cdp_slice.aep_catalog import aep_specs_for_keys
from core.audit.cdp_slice.beacon import classify_platform
from core.platform.ids import PLATFORM_AEP_WEBSDK


class AepPlatformSlice:
    platform_id = PLATFORM_AEP_WEBSDK

    def specs(self, scope):
        return {spec.key: spec for spec in aep_specs_for_keys(scope)}

    def is_tracking(self, url):
        return classify_platform(url) == self.platform_id

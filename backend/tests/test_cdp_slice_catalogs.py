from core.audit.cdp_slice.aep_catalog import aep_slice_keys, launch_slice_keys
from core.audit.cdp_slice.runner import (
    AEP_SLICE_KEYS,
    BASE_SLICE_KEYS,
    GTM_SLICE_KEYS,
    LAUNCH_SLICE_KEYS,
    scoped_cdp_keys,
)


def test_catalog_counts_match_expected_platform_coverage():
    assert len(aep_slice_keys()) == 67
    assert len(launch_slice_keys()) == 67
    assert len(BASE_SLICE_KEYS) == 3
    assert len(GTM_SLICE_KEYS) == 67


def test_launch_slice_excludes_only_mobile_only_gestures():
    aep_keys = set(aep_slice_keys())
    launch_keys = set(launch_slice_keys())

    assert aep_keys == launch_keys
    assert len(AEP_SLICE_KEYS - LAUNCH_SLICE_KEYS) == 0
    assert len(GTM_SLICE_KEYS - LAUNCH_SLICE_KEYS) == 0


def test_scoped_cdp_keys_uses_platform_specific_universe():
    assert scoped_cdp_keys(None, platform_id="launch") == LAUNCH_SLICE_KEYS
    assert scoped_cdp_keys(None, platform_id="aep_websdk") == AEP_SLICE_KEYS
    assert scoped_cdp_keys(None, platform_id="gtm") == GTM_SLICE_KEYS

    requested = ["page_load", "pinch_zoom", "button_click", "pull_to_refresh"]
    assert scoped_cdp_keys(requested, platform_id="launch") == {
        "page_load",
        "button_click",
    }
    assert scoped_cdp_keys(requested, platform_id="aep_websdk") == {
        "page_load",
        "button_click",
    }
    assert scoped_cdp_keys(requested, platform_id="gtm") == {
        "page_load",
        "button_click",
    }

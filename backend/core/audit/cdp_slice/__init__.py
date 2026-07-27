"""CDP/nodriver audit interaction slice (page_load, button_click, scroll + full AEP)."""

from core.audit.cdp_slice.runner import (
    AEP_SLICE_KEYS,
    BASE_SLICE_KEYS,
    CDP_SLICE_KEYS,
    merge_cdp_slice_scenarios,
    run_cdp_interaction_slice,
    scoped_cdp_keys,
)
from core.browser.nodriver_pool import nodriver_enabled

__all__ = [
    "AEP_SLICE_KEYS",
    "BASE_SLICE_KEYS",
    "CDP_SLICE_KEYS",
    "merge_cdp_slice_scenarios",
    "nodriver_enabled",
    "run_cdp_interaction_slice",
    "scoped_cdp_keys",
]

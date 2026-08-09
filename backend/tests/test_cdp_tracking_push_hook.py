"""CDP Tracking Collector push-hook parity checks (Phase 1)."""

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT


def test_cdp_tracking_hooks_include_push_wrap_and_satellite():
    scripts = cdp_runtime._tracking_collector_hooks()
    assert scripts, "expected at least data-layer hook for CDP install_hooks"
    joined = "\n".join(scripts)
    assert "hookPush" in joined or "__healProofPushWrapper" in joined
    assert "_satellite" in joined
    assert "adobeDataLayer" in joined
    assert "dataLayer" in joined
    # Same canonical Playwright script (parity).
    assert any(s == AUDIT_DATA_LAYER_HOOK_SCRIPT for s in scripts)


def test_drain_tracking_capture_is_exported():
    assert callable(getattr(cdp_runtime, "drain_tracking_capture", None))
    assert callable(getattr(cdp_runtime, "install_hooks", None))

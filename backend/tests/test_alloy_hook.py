"""Tests for alloy call-site capture hook (Tracking Collector Phase 1)."""

from core.audit.alloy_hook import (
    ALLOY_CAPTURE_GLOBAL,
    ALLOY_HOOK_SCRIPT,
    ALLOY_SEQUENCE_GLOBAL,
)
from core.audit.data_layer_hook import as_self_invoking_init_script


def test_alloy_hook_script_is_self_invoking():
    script = ALLOY_HOOK_SCRIPT.strip()
    assert script.startswith("(() =>")
    assert script.endswith("})();")
    assert "__xdrAlloyHookInstalled" in script


def test_alloy_hook_wraps_alloy_and_alloy_ns():
    script = ALLOY_HOOK_SCRIPT
    assert "hookNamedInstance" in script
    assert '"alloy"' in script or "'alloy'" in script
    assert "__alloyNS" in script
    assert "__xdrAlloyWrapped" in script
    assert ALLOY_CAPTURE_GLOBAL in script
    assert ALLOY_SEQUENCE_GLOBAL in script


def test_alloy_hook_records_send_event_fields():
    script = ALLOY_HOOK_SCRIPT
    assert "sendEvent" in script or "command" in script
    assert "eventType" in script
    assert "xdmSummary" in script
    assert "datastreamId" in script
    assert "__xdrAlloyResync" in script


def test_alloy_hook_as_self_invoking_idempotent():
    assert as_self_invoking_init_script(ALLOY_HOOK_SCRIPT) == ALLOY_HOOK_SCRIPT


def test_alloy_hook_forwards_to_original():
    """Wrapper must call original alloy (never swallow sendEvent)."""
    script = ALLOY_HOOK_SCRIPT
    assert "return fn.apply(this, arguments)" in script

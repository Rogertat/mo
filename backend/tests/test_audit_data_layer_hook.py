"""Tests for audit Data Layer capture hook script."""

from core.audit.data_layer_hook import (
    AUDIT_DATA_LAYER_HOOK_SCRIPT,
    as_self_invoking_init_script,
)
from core.heal.launch.core.runtime_proof import DATA_LAYER_HOOK_SCRIPT


def test_audit_and_heal_share_canonical_hook_script():
    assert DATA_LAYER_HOOK_SCRIPT == AUDIT_DATA_LAYER_HOOK_SCRIPT


def test_hook_script_is_self_invoking_for_playwright():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT.strip()
    assert script.startswith("(() =>")
    assert script.endswith("})();")
    assert "window.__healProofHookInstalled = true" in script


def test_as_self_invoking_init_script_wraps_bare_arrow_function():
    wrapped = as_self_invoking_init_script("() => { window.foo = 1; }")
    assert wrapped.strip() == "(() => { window.foo = 1; })();"


def test_as_self_invoking_init_script_idempotent_on_iife():
    iife = "(() => { window.foo = 1; })();"
    assert as_self_invoking_init_script(iife) == iife


def test_hook_script_bootstraps_and_watches_standard_globals():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "__healProofHookInstalled" in script
    assert "watchGlobal" in script
    assert "adobeDataLayer" in script
    assert "dataLayer" in script
    assert "digitalData" in script
    assert "citiData" in script
    assert "__healProofResyncLayers" in script


def test_hook_script_rewraps_push_replaced_by_launch_or_gtm():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "target.push.__healProofPushWrapper" in script
    assert 'Object.defineProperty(wrapped, "__healProofPushWrapper"' in script
    assert "target.__healProofHooked) return" not in script


def test_hook_script_captures_satellite_track():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "hookSatelliteTrack" in script
    assert "_satellite" in script
    assert "eventName" in script


def test_hook_script_bounds_sanitizes_and_persists_capture_envelopes():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "MAX_CAPTURE_ENTRIES = 500" in script
    assert "REDACTED_KEYS" in script
    assert "[REDACTED]" in script
    assert "__healProofCaptureEntries" in script
    assert "namespace" in script
    assert "captured_at" in script
    assert "monotonic_ms" in script
    assert "__healProofCaptureBufferV1" in script

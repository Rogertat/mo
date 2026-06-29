"""Tests for audit Data Layer capture hook script."""

from services.audit_data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT
from services.adobe_heal_runtime_proof import DATA_LAYER_HOOK_SCRIPT


def test_audit_and_heal_share_canonical_hook_script():
    assert DATA_LAYER_HOOK_SCRIPT == AUDIT_DATA_LAYER_HOOK_SCRIPT


def test_hook_script_bootstraps_and_watches_standard_globals():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "__healProofHookInstalled" in script
    assert "watchGlobal" in script
    assert "adobeDataLayer" in script
    assert "dataLayer" in script
    assert "digitalData" in script
    assert "__healProofResyncLayers" in script


def test_hook_script_captures_satellite_track():
    script = AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "hookSatelliteTrack" in script
    assert "_satellite" in script
    assert "eventName" in script

"""Fix 3 — the single authoritative 'AEP Web SDK present' definition + its rollout flags.

``aep_websdk_present`` is the one definition both detection engines (quick_scan + the deep audit
engine) now share, so they can no longer disagree on the same site.
"""

from __future__ import annotations

from core.platform.aep_websdk.scan_detector import aep_websdk_present
from env_defaults import (
    env_aep_edge_validation_enabled,
    env_aep_unified_presence_enabled,
)


def test_alloy_alone_is_present():
    # The alloy global / __alloyNS attaches early and is a specific, reliable signal.
    assert aep_websdk_present(has_alloy=True, has_launch=False, has_interact_ee=False) is True


def test_launch_plus_live_ee_is_present():
    assert aep_websdk_present(has_alloy=False, has_launch=True, has_interact_ee=True) is True


def test_launch_alone_is_not_present():
    # Launch commonly deploys classic Analytics — must not be misread as AEP.
    assert aep_websdk_present(has_alloy=False, has_launch=True, has_interact_ee=False) is False


def test_ee_alone_without_launch_or_alloy_is_not_present():
    assert aep_websdk_present(has_alloy=False, has_launch=False, has_interact_ee=True) is False


def test_nothing_is_not_present():
    assert aep_websdk_present(has_alloy=False, has_launch=False, has_interact_ee=False) is False


def test_all_signals_present():
    assert aep_websdk_present(has_alloy=True, has_launch=True, has_interact_ee=True) is True


def test_matches_quick_scan_truth_table():
    # Exhaustive parity with the historical quick_scan formula:
    #   has_alloy or ((launch or satellite or has_alloy) and has_interact_ee)
    for a in (False, True):
        for l in (False, True):
            for e in (False, True):
                legacy = a or ((l or a) and e)
                assert aep_websdk_present(has_alloy=a, has_launch=l, has_interact_ee=e) is bool(legacy)


# ---- rollout flags default ON since 2026-07-02 (env vars remain as kill switches) ----------- #

def test_edge_validation_flag_defaults_on(monkeypatch):
    monkeypatch.delenv("AEP_HEAL_EDGE_VALIDATION", raising=False)
    assert env_aep_edge_validation_enabled() is True


def test_edge_validation_flag_kill_switch(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "false")
    assert env_aep_edge_validation_enabled() is False


def test_unified_presence_flag_defaults_on(monkeypatch):
    monkeypatch.delenv("AEP_UNIFIED_PRESENCE", raising=False)
    assert env_aep_unified_presence_enabled() is True


def test_unified_presence_flag_kill_switch(monkeypatch):
    monkeypatch.setenv("AEP_UNIFIED_PRESENCE", "off")
    assert env_aep_unified_presence_enabled() is False

"""Phase 4 offline soak: collector coverage across registry keys x 3 platforms.

Does not hit the network. Validates catalog-agnostic Event/Tracking/Network
correlation inheritance for the full interaction catalog (70 registry + dormant
``cta`` = 71), CDP gesture exclusions, and feedback observe-only Event rules.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.audit.alloy_hook import ALLOY_HOOK_SCRIPT
from core.audit.cdp_slice.aep_catalog import (
    ACTIVE_SLICE_EXCLUDED_KEYS,
    AEP_INTERACTION_SPECS,
    active_slice_keys,
)
from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.collectors.event_collector import (
    EXPECTED_DOM_EVENTS_BY_CATEGORY,
    annotate_event_capture,
    category_for_filter_key,
    expected_dom_events_for_filter_key,
    EventCapture,
)
from core.audit.collectors.evidence_correlate import correlate_collectors
from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT
from core.audit.event_hook import EVENT_COLLECTOR_HOOK_SCRIPT
from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK as BP_AEP,
    PLATFORM_GTM as BP_GTM,
    default_tracking_blueprint_rows,
)
from core.interaction.cdp.evidence_window import build_evidence_window
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH

# Runtime / CDP platform ids (canonical).
PLATFORMS = (PLATFORM_LAUNCH, PLATFORM_AEP_WEBSDK, PLATFORM_GTM)

# Blueprint seed platform ids (legacy adobe_launch string).
BP_PLATFORMS = (PLATFORM_ADOBE_LAUNCH, BP_AEP, BP_GTM)

_REGISTRY_PATH = (
    Path(__file__).resolve().parents[1]
    / "core"
    / "constants"
    / "audit_interaction_registry.json"
)

FEEDBACK_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
    }
)

# Canonical "71" = registry keys + dormant Launch blueprint ``cta``.
DORMANT_KEYS = frozenset({"cta"})

# Synthetic network URL shapes per platform (classifier-facing, not live).
_PLATFORM_BEACON = {
    PLATFORM_LAUNCH: {
        "url": "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=CTA",
        "body": "",
        "platform": "launch",
        "prefer": "click",
    },
    PLATFORM_AEP_WEBSDK: {
        "url": "https://edge.adobedc.net/ee/v1/interact",
        "body": json.dumps(
            {
                "events": [
                    {
                        "xdm": {
                            "eventType": "web.webinteraction.linkClicks",
                            "web": {
                                "webInteraction": {
                                    "name": "Soak CTA",
                                    "type": "other",
                                }
                            },
                        }
                    }
                ]
            }
        ),
        "platform": "aep_websdk",
        "prefer": "click",
    },
    PLATFORM_GTM: {
        "url": "https://www.google-analytics.com/g/collect?v=2&en=select_content",
        "body": "",
        "platform": "gtm",
        "prefer": "click",
    },
}


def _registry_keys() -> list[str]:
    data = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    return [str(row["key"]) for row in data["filter_keys"] if isinstance(row, dict)]


def _catalog_71() -> list[str]:
    keys = list(_registry_keys())
    for extra in sorted(DORMANT_KEYS):
        if extra not in keys:
            keys.append(extra)
    return keys


def test_registry_has_70_keys_and_catalog_71_with_cta():
    registry = _registry_keys()
    assert len(registry) == 70
    assert "cta" not in registry
    catalog = _catalog_71()
    assert len(catalog) == 71
    assert "cta" in catalog
    assert "page_load" in catalog


def test_every_catalog_key_has_event_category_and_expected_map():
    missing_category = []
    unknown_category = []
    for key in _catalog_71():
        cat = category_for_filter_key(key)
        if not cat:
            missing_category.append(key)
            continue
        if cat not in EXPECTED_DOM_EVENTS_BY_CATEGORY:
            unknown_category.append((key, cat))
        # expected_dom_events_for_filter_key must always return a frozenset
        expected = expected_dom_events_for_filter_key(key)
        assert isinstance(expected, frozenset)
    assert not missing_category, f"keys missing category map: {missing_category}"
    assert not unknown_category, f"unknown categories: {unknown_category}"


def test_feedback_keys_are_observe_only_for_event_collector():
    for key in FEEDBACK_KEYS:
        assert category_for_filter_key(key) == "feedback"
        assert expected_dom_events_for_filter_key(key) == frozenset()
        capture = annotate_event_capture(EventCapture(events=[]), filter_key=key)
        assert capture.matched_expected is True
        assert capture.miss_reason == ""


def test_cdp_gesture_exclusions_documented_and_counted():
    assert ACTIVE_SLICE_EXCLUDED_KEYS == frozenset(
        {"pinch_zoom", "pull_to_refresh", "long_press"}
    )
    all_keys = {spec.key for spec in AEP_INTERACTION_SPECS}
    assert ACTIVE_SLICE_EXCLUDED_KEYS <= all_keys
    active = active_slice_keys()
    assert len(active) == 67
    for excluded in ACTIVE_SLICE_EXCLUDED_KEYS:
        assert excluded not in active
        # Event Collector still defines expectations for Playwright gesture_probe.
        assert expected_dom_events_for_filter_key(excluded)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_matrix_correlation_per_platform_sample_click(platform: str):
    """One representative click key per platform — E+T+N correlate without live browser."""
    beacon = _PLATFORM_BEACON[platform]
    tracking = {
        PLATFORM_LAUNCH: {
            "push_count": 1,
            "satellite_track_count": 1,
            "alloy_call_count": 0,
            "pushes": [
                {"namespace": "adobeDataLayer", "payload": {"event": "clickInteraction"}}
            ],
            "satellite_tracks": [
                {"namespace": "_satellite.track", "payload": {"event": "cta"}}
            ],
        },
        PLATFORM_AEP_WEBSDK: {
            "push_count": 0,
            "satellite_track_count": 0,
            "alloy_call_count": 1,
            "alloy_calls": [
                {
                    "command": "sendEvent",
                    "eventType": "web.webinteraction.linkClicks",
                }
            ],
        },
        PLATFORM_GTM: {
            "push_count": 1,
            "satellite_track_count": 0,
            "alloy_call_count": 0,
            "pushes": [{"namespace": "dataLayer", "payload": {"event": "select_content"}}],
        },
    }[platform]
    events = {
        "event_count": 1,
        "types_seen": ["click"],
        "matched_expected": True,
        "expected_types": ["click"],
        "events": [{"type": "click", "tag": "BUTTON"}],
    }
    window = build_evidence_window(
        [
            {
                "url": beacon["url"],
                "body": beacon.get("body") or "",
                "platform": beacon["platform"],
            }
        ],
        platform_id=platform if platform != PLATFORM_LAUNCH else "launch",
        since=0,
        prefer=beacon["prefer"],
        tracking=tracking,
        events=events,
        control_label="Soak CTA",
    )
    assert window.get("matched") is True
    corr = window["correlation"]
    assert "E=yes" in corr["summary"]
    assert "T=yes" in corr["summary"]
    assert "N=yes" in corr["summary"]
    assert corr["log_sections"]["EVENT_TIMELINE"]
    assert corr["log_sections"]["TRACKING_CALLS"]
    assert corr["log_sections"]["NETWORK_BEACONS"]


def test_full_71_x_3_offline_correlation_smoke():
    """Every catalog key x platform produces a correlation payload (catalog-agnostic)."""
    failures: list[str] = []
    for key in _catalog_71():
        expected = expected_dom_events_for_filter_key(key)
        # Synthetic event matching category when expected non-empty; empty for feedback.
        if expected:
            sample_type = sorted(expected)[0]
            events = {
                "event_count": 1,
                "types_seen": [sample_type],
                "matched_expected": True,
                "expected_types": sorted(expected),
                "events": [{"type": sample_type}],
            }
        else:
            events = {
                "event_count": 0,
                "types_seen": [],
                "matched_expected": True,
                "expected_types": [],
                "events": [],
                "miss_reason": "",
            }
        for platform in PLATFORMS:
            corr = correlate_collectors(
                events=events,
                tracking={"push_count": 0, "alloy_call_count": 0},
                network_matched=False,
                network_beacon_count=0,
                filter_key=key,
            )
            if "summary" not in corr or "layers" not in corr:
                failures.append(f"{platform}/{key}: missing correlation shape")
            if key in FEEDBACK_KEYS and corr["layers"]["event"].get("miss_reason"):
                failures.append(f"{platform}/{key}: feedback should not miss on empty E")
    assert not failures, "\n".join(failures[:20])


def test_shared_hooks_cover_all_three_platforms():
    """Launch/AEP/GTM share the same collector install surface (no per-platform forks)."""
    assert "adobeDataLayer" in AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "dataLayer" in AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "_satellite" in AUDIT_DATA_LAYER_HOOK_SCRIPT
    assert "__xdrAuditAlloyCalls" in ALLOY_HOOK_SCRIPT
    assert "__xdrAuditDomEvents" in EVENT_COLLECTOR_HOOK_SCRIPT
    # Observe pushes — never site ACDL addEventListener.
    assert "adobeDataLayer.addEventListener" not in EVENT_COLLECTOR_HOOK_SCRIPT
    assert "adobeDataLayer.addEventListener" not in AUDIT_DATA_LAYER_HOOK_SCRIPT
    tracking_hooks = cdp_runtime._tracking_collector_hooks()
    event_hooks = cdp_runtime._event_collector_hooks()
    assert tracking_hooks
    assert event_hooks


def test_blueprint_platform_counts_align_with_soak_docs():
    rows = default_tracking_blueprint_rows()
    by_platform = {}
    for row in rows:
        plat = row["platform"]
        by_platform.setdefault(plat, set()).add(row["interaction_filter_key"])
    assert len(by_platform[PLATFORM_ADOBE_LAUNCH]) == 71
    assert len(by_platform[BP_GTM]) == 68
    assert len(by_platform[BP_AEP]) == 67
    # Feedback observe-only keys are in Event map even when AEP blueprints omit some.
    for key in FEEDBACK_KEYS:
        assert category_for_filter_key(key) == "feedback"

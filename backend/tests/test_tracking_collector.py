"""Tests for unified TrackingCollector drain (Phase 1)."""

from __future__ import annotations

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.collectors.tracking_collector import (
    TrackingCapture,
    TrackingCollector,
    TrackingWindowMark,
    tracking_capture_from_drain_payload,
)
from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT
from core.audit.alloy_hook import ALLOY_HOOK_SCRIPT
from core.interaction.cdp.evidence_window import build_evidence_window


def test_tracking_capture_from_drain_splits_satellite_and_pushes():
    payload = {
        "entries": [
            {
                "index": 1,
                "namespace": "adobeDataLayer",
                "capture_kind": "push",
                "payload": {"event": "clickInteraction"},
            },
            {
                "index": 2,
                "namespace": "_satellite.track",
                "capture_kind": "track",
                "payload": {"event": "cta"},
            },
            {
                "index": 0,
                "namespace": "dataLayer",
                "capture_kind": "existing",
                "payload": {"event": "old"},
            },
        ],
        "alloy_calls": [
            {
                "index": 0,
                "command": "sendEvent",
                "eventType": "web.webinteraction.linkClicks",
            }
        ],
        "end_capture_sequence": 3,
        "end_alloy_sequence": 1,
    }
    # Drain JS already filters capture_kind=existing; parser still splits namespaces.
    capture = tracking_capture_from_drain_payload(
        {
            "entries": [e for e in payload["entries"] if e["capture_kind"] != "existing"],
            "alloy_calls": payload["alloy_calls"],
            "end_capture_sequence": 3,
            "end_alloy_sequence": 1,
        },
        mark=TrackingWindowMark(capture_sequence=1, alloy_sequence=0),
    )
    assert capture.push_count == 1
    assert capture.satellite_track_count == 1
    assert capture.alloy_call_count == 1
    assert capture.alloy_calls[0]["eventType"] == "web.webinteraction.linkClicks"
    evidence = capture.to_evidence_dict()
    assert evidence["alloy_call_count"] == 1
    assert evidence["push_count"] == 1


def test_tracking_window_mark_from_mapping():
    mark = TrackingWindowMark.from_mapping(
        {"capture_sequence": 4, "alloy_sequence": 2, "push_count": 9}
    )
    assert mark.capture_sequence == 4
    assert mark.alloy_sequence == 2
    assert mark.push_count == 9
    assert TrackingWindowMark.from_mapping(None).capture_sequence == 0


def test_cdp_install_hooks_bundle_includes_datalayer_and_alloy():
    scripts = cdp_runtime._tracking_collector_hooks()
    joined = "\n".join(scripts)
    assert AUDIT_DATA_LAYER_HOOK_SCRIPT in scripts or "__healProofHookInstalled" in joined
    assert ALLOY_HOOK_SCRIPT in scripts or "__xdrAlloyHookInstalled" in joined
    assert "adobeDataLayer" in joined
    assert "__xdrAuditAlloyCalls" in joined


def test_evidence_window_embeds_tracking_without_changing_beacon_match():
    beacons = [
        {
            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=Click",
            "body": "",
            "platform": "launch",
            "t": 1.0,
        }
    ]
    tracking = {
        "push_count": 1,
        "alloy_call_count": 0,
        "pushes": [{"namespace": "adobeDataLayer", "payload": {"event": "click"}}],
    }
    window = build_evidence_window(
        beacons,
        platform_id="launch",
        since=0,
        prefer="click",
        tracking=tracking,
    )
    assert window["matched"] is True
    assert window["tracking"]["push_count"] == 1
    # Network verdict unchanged by tracking attachment.
    assert window["observed_reason"] == "matched_platform_beacon"


def test_empty_tracking_omitted_from_evidence_window():
    window = build_evidence_window(
        [],
        platform_id="aep_websdk",
        since=0,
        prefer="click",
        tracking={},
    )
    assert "tracking" not in window


def test_tracking_collector_js_snippets_reference_shared_globals():
    assert "__healProofCaptureEntries" in TrackingCollector.DRAIN_JS
    assert "__xdrAuditAlloyCalls" in TrackingCollector.DRAIN_JS
    assert "__healProofCaptureSequence" in TrackingCollector.MARK_JS
    assert "__xdrAuditAlloySequence" in TrackingCollector.MARK_JS
    assert "__healProofResyncLayers" in TrackingCollector.RESYNC_JS
    assert "__xdrAlloyResync" in TrackingCollector.RESYNC_JS


def test_tracking_capture_default_empty():
    capture = TrackingCapture()
    assert capture.push_count == 0
    assert capture.alloy_call_count == 0
    assert capture.to_evidence_dict()["alloy_calls"] == []

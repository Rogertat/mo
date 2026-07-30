from __future__ import annotations

from core.interaction.cdp.evidence_window import build_evidence_window


def test_build_evidence_window_tracks_indices_and_best_match():
    beacons = [
        {
            "platform": "launch",
            "url": "https://metrics.example.com/b/ss/test?pageName=Home",
            "body": "",
            "ts_ms": 1000,
        },
        {
            "platform": "launch",
            "url": "https://metrics.example.com/b/ss/test?pe=lnk_o&pev2=CTA",
            "body": "",
            "ts_ms": 2000,
        },
    ]
    window = build_evidence_window(
        beacons,
        platform_id="launch",
        since=1,
        prefer="click",
        control_label="CTA",
        action_id="cta-1",
        frame_id="main",
        started_at_ms=1500,
    )
    assert window["start_index"] == 1
    assert window["end_index"] == 2
    assert window["window_count"] == 1
    assert window["platform_beacon_count"] == 1
    assert window["matched"] is True
    assert window["prefer"] == "click"
    assert "pev2=CTA" in window["best_beacon_url"]
    assert window["action_id"] == "cta-1"
    assert window["frame_id"] == "main"
    assert window["observed_reason"] == "matched_platform_beacon"
    assert window["correlated_beacon_ids"]


def test_build_evidence_window_handles_empty_match():
    beacons = [
        {
            "platform": "gtm",
            "url": "https://www.google-analytics.com/g/collect?en=page_view",
            "body": "",
        }
    ]
    window = build_evidence_window(
        beacons,
        platform_id="launch",
        since=0,
        prefer="click",
    )
    assert window["platform_beacon_count"] == 0
    assert window["matched"] is False
    assert window["best_beacon_url"] == ""
    assert window["not_observed_reason"] == "no_qualifying_beacon"

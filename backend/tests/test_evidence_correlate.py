"""Tests for Phase 3 Event+Tracking+Network correlation."""

from __future__ import annotations

from core.audit.collectors.evidence_correlate import (
    append_collector_ui_suffix,
    correlate_collectors,
    correlate_from_evidence_window,
    format_correlation_log_lines,
)
from core.interaction.cdp.evidence_window import build_evidence_window
from core.interaction.detection_logger import build_page_interaction_rollup_lines


def test_correlate_collectors_summary_and_soft_hints():
    corr = correlate_collectors(
        events={
            "event_count": 1,
            "types_seen": ["click"],
            "matched_expected": True,
            "events": [{"type": "click", "tag": "BUTTON"}],
        },
        tracking={
            "push_count": 1,
            "pushes": [
                {
                    "namespace": "adobeDataLayer",
                    "payload": {"event": "clickInteraction"},
                }
            ],
            "alloy_call_count": 0,
            "satellite_track_count": 0,
        },
        network_matched=False,
        network_beacon_count=0,
        filter_key="button_click",
    )
    assert "E=yes(click)" in corr["summary"]
    assert "T=yes" in corr["summary"]
    assert "N=no" in corr["summary"]
    assert "tracking_without_beacon" in corr["hints"]
    assert corr["ui_suffix"].startswith("collectors:")
    assert corr["log_sections"]["EVENT_TIMELINE"]
    assert "clickInteraction" in corr["log_sections"]["TRACKING_CALLS"][0]


def test_correlate_pass_path_no_status_hints_required():
    corr = correlate_collectors(
        events={"event_count": 1, "types_seen": ["click"], "matched_expected": True, "events": [{"type": "click"}]},
        tracking={"push_count": 0, "alloy_call_count": 1, "alloy_calls": [{"command": "sendEvent", "eventType": "web.webinteraction.linkClicks"}]},
        network_matched=True,
        network_beacon_count=1,
        best_beacon_url="https://edge.example/ee/v1/interact",
        best_beacon_summary={"event_type": "web.webinteraction.linkClicks"},
    )
    assert "N=yes" in corr["summary"]
    assert "alloy" in corr["summary"]
    assert corr["log_sections"]["NETWORK_BEACONS"][0].startswith("matched")


def test_append_collector_ui_suffix_idempotent():
    first = append_collector_ui_suffix(
        "No matching beacon.",
        {"ui_suffix": "collectors: E=no T=no N=no"},
    )
    assert "collectors:" in first
    second = append_collector_ui_suffix(first, {"ui_suffix": "collectors: E=no T=no N=no"})
    assert second.count("collectors:") == 1


def test_build_evidence_window_embeds_correlation():
    window = build_evidence_window(
        [
            {
                "platform": "launch",
                "url": "https://metrics.example.com/b/ss/test?pe=lnk_o&pev2=CTA",
                "body": "",
            }
        ],
        platform_id="launch",
        since=0,
        prefer="click",
        tracking={
            "push_count": 1,
            "pushes": [{"namespace": "adobeDataLayer", "payload": {"event": "click"}}],
        },
        events={
            "event_count": 1,
            "types_seen": ["click"],
            "matched_expected": True,
            "events": [{"type": "click", "tag": "A"}],
        },
    )
    assert window["matched"] is True
    assert "correlation" in window
    assert "N=yes" in window["correlation"]["summary"]
    assert window["correlation"]["layers"]["event"]["present"] is True


def test_format_correlation_log_lines_sections():
    corr = correlate_collectors(
        events={"event_count": 1, "types_seen": ["scroll"], "events": [{"type": "scroll"}]},
        tracking={},
        network_matched=True,
        best_beacon_url="https://example/b/ss/x",
    )
    lines = format_correlation_log_lines(corr, stamp="12:00:00")
    text = "\n".join(lines)
    assert "EVENT_TIMELINE" in text
    assert "TRACKING_CALLS" in text
    assert "NETWORK_BEACONS" in text
    assert "collectors:" in text


def test_rollup_details_include_collector_sections():
    scenarios = [
        {
            "scenario_id": "cdp_launch_button_click",
            "scenario_title": "Button Click",
            "status": "PASS",
            "interaction_filter_key": "button_click",
            "element_metadata": {"control_label": "Sign up"},
            "ui_details": "Beacon observed | collectors: E=yes(click) T=yes N=yes",
            "evidence_window": {
                "matched": True,
                "observed_reason": "matched_platform_beacon",
                "platform_beacon_count": 1,
                "best_beacon_url": "https://metrics.example.com/b/ss/x?pe=lnk_o",
                "events": {
                    "event_count": 1,
                    "types_seen": ["click"],
                    "matched_expected": True,
                    "events": [{"type": "click", "tag": "BUTTON"}],
                },
                "tracking": {
                    "push_count": 1,
                    "pushes": [
                        {"namespace": "adobeDataLayer", "payload": {"event": "cta"}}
                    ],
                },
            },
        }
    ]
    _, detail = build_page_interaction_rollup_lines(
        "https://example.com/",
        inventory=[],
        scenarios=scenarios,
        stamp="12:00:00",
    )
    text = "\n".join(detail)
    assert "EVENT_TIMELINE" in text
    assert "TRACKING_CALLS" in text
    assert "NETWORK_BEACONS" in text
    assert "collectors:" in text


def test_correlate_from_existing_window_correlation_passthrough():
    window = {
        "matched": True,
        "correlation": {"summary": "E=yes T=yes N=yes", "hints": []},
    }
    corr = correlate_from_evidence_window(window)
    assert corr["summary"] == "E=yes T=yes N=yes"

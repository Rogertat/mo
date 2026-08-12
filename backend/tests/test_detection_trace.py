"""Phase 7 — structured detection_trace event helpers."""

from __future__ import annotations

import logging

from core.audit.detection_trace import (
    EVENT_BEACON_WAIT,
    EVENT_CONSENT_STATE,
    EVENT_ELEMENT_EXCLUDED,
    EVENT_INTERACTION_COMPLETED,
    EVENT_INTERACTION_STARTED,
    EVENT_MAPPING_RESOLUTION,
    log_beacon_wait_result,
    log_consent_state,
    log_element_excluded_from_scope,
    log_interaction_completed,
    log_interaction_started,
    log_mapping_resolution,
    summarize_beacon_entries,
)


def test_detection_trace_events_emit(caplog):
    with caplog.at_level(logging.INFO, logger="audit.detection"):
        log_element_excluded_from_scope(
            element="Products",
            key="hover_dropdown",
            rule="explicit_interaction_kind",
            confidence=0.95,
        )
        log_beacon_wait_result(
            kind_expected="click",
            matched=False,
            other_kinds="page_view×1",
            platform_id="launch",
            timeout_s=4.0,
        )
        log_consent_state(
            vendor="OneTrust",
            accepted=True,
            recollected=True,
            cmp_detected=True,
        )
        log_mapping_resolution(
            metric="CTA Click",
            matched_rule="RL-cta",
            matched_field="rule_name",
            trigger_resolution="match",
            classification="mapped",
            reason_code="rule_action_chain_match",
        )

    messages = " ".join(r.message for r in caplog.records)
    assert EVENT_ELEMENT_EXCLUDED in messages
    assert EVENT_BEACON_WAIT in messages
    assert EVENT_CONSENT_STATE in messages
    assert EVENT_MAPPING_RESOLUTION in messages
    assert "hover_dropdown" in messages
    assert "OneTrust" in messages
    assert "RL-cta" in messages


def test_interaction_lifecycle_events_include_meta_and_beacons(caplog):
    beacons = [
        {
            "url": "https://example.com/b/ss/1",
            "platform": "launch",
            "method": "GET",
            "kind": "click",
            "body": "events=click",
        }
    ]
    with caplog.at_level(logging.INFO, logger="audit.detection"):
        log_interaction_started(
            url="https://example.com/",
            filter_key="button_click",
            platform_id="launch",
            action="click",
            control_label="Buy now",
            selector="#buy",
            mapped_keys=["button_click"],
            metadata={"selector": "#buy", "tag": "button"},
            since_index=3,
        )
        log_beacon_wait_result(
            kind_expected="click",
            matched=True,
            platform_id="launch",
            filter_key="button_click",
            control_label="Buy now",
            action="click",
            selector="#buy",
            since_index=3,
            window_beacon_count=1,
            beacons=beacons,
        )
        log_interaction_completed(
            url="https://example.com/",
            filter_key="button_click",
            platform_id="launch",
            action="click",
            control_label="Buy now",
            selector="#buy",
            status="PASS",
            detail="Matched click beacon",
            duration_s=1.25,
            metadata={"selector": "#buy", "runtime_detected_key": "button_click"},
            evidence_window={"matched": True, "window_count": 1},
            beacons=beacons,
        )

    messages = " ".join(r.message for r in caplog.records)
    assert EVENT_INTERACTION_STARTED in messages
    assert EVENT_INTERACTION_COMPLETED in messages
    assert EVENT_BEACON_WAIT in messages
    assert "button_click" in messages
    assert "Buy now" in messages
    assert "beacons" in messages


def test_summarize_beacon_entries_truncates_body():
    rows = summarize_beacon_entries(
        [
            {
                "url": "https://example.com/collect",
                "platform": "aep_websdk",
                "method": "POST",
                "post_data": "x" * 300,
                "kind": "click",
            }
        ]
    )
    assert len(rows) == 1
    assert rows[0]["platform"] == "aep_websdk"
    assert len(rows[0]["body_preview"]) <= 160

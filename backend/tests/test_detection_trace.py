"""Phase 7 — structured detection_trace event helpers."""

from __future__ import annotations

import logging

from core.audit.detection_trace import (
    EVENT_BEACON_WAIT,
    EVENT_CONSENT_STATE,
    EVENT_ELEMENT_EXCLUDED,
    EVENT_MAPPING_RESOLUTION,
    log_beacon_wait_result,
    log_consent_state,
    log_element_excluded_from_scope,
    log_mapping_resolution,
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

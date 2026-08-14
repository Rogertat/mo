"""Tests for Event Collector hook + drain (Phase 2)."""

from __future__ import annotations

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.collectors.event_collector import (
    EXPECTED_DOM_EVENTS_BY_CATEGORY,
    EventCapture,
    EventCollector,
    EventWindowMark,
    annotate_event_capture,
    category_for_filter_key,
    event_capture_from_drain_payload,
    expected_dom_events_for_filter_key,
)
from core.audit.event_hook import (
    EVENT_CAPTURE_GLOBAL,
    EVENT_COLLECTOR_HOOK_SCRIPT,
    EVENT_SEQUENCE_GLOBAL,
)
from core.interaction.cdp.evidence_window import build_evidence_window


def test_event_hook_script_is_self_invoking_and_idempotent():
    script = EVENT_COLLECTOR_HOOK_SCRIPT.strip()
    assert script.startswith("(() =>")
    assert script.endswith("})();")
    assert "__xdrEventHookInstalled" in script
    assert "__xdrEventListenersAttached" in script
    assert EVENT_CAPTURE_GLOBAL in script
    assert EVENT_SEQUENCE_GLOBAL in script


def test_event_hook_listens_for_core_types_and_throttles_scroll():
    script = EVENT_COLLECTOR_HOOK_SCRIPT
    for event_type in ("click", "change", "input", "submit", "scroll", "pointerenter"):
        assert f'"{event_type}"' in script
    assert "SCROLL_THROTTLE_MS" in script
    assert "data-cdp-audit-uid" in script
    assert "addEventListener(type, record, true)" in script
    assert "preventDefault" not in script


def test_expected_dom_events_cover_all_taxonomy_categories():
    required = {
        "page_lifecycle",
        "click",
        "hover",
        "scroll",
        "input",
        "selection",
        "popup_overlay",
        "navigation",
        "gesture",
        "media",
        "feedback",
        "authentication",
    }
    assert required <= set(EXPECTED_DOM_EVENTS_BY_CATEGORY)
    assert "click" in expected_dom_events_for_filter_key("button_click")
    assert "scroll" in expected_dom_events_for_filter_key("parallax_scroll")
    assert expected_dom_events_for_filter_key("loading_indicators") == frozenset()
    assert category_for_filter_key("login") == "authentication"


def test_annotate_click_match_and_miss_reasons():
    matched = annotate_event_capture(
        EventCapture(events=[{"type": "click", "tag": "BUTTON"}]),
        filter_key="button_click",
    )
    assert matched.matched_expected is True
    assert matched.miss_reason == ""

    missing = annotate_event_capture(
        EventCapture(events=[]),
        filter_key="button_click",
        action_succeeded=False,
    )
    assert missing.matched_expected is False
    assert missing.miss_reason == "dom_event_missing"

    unobs = annotate_event_capture(
        EventCapture(events=[]),
        filter_key="button_click",
        action_succeeded=True,
    )
    assert unobs.miss_reason == "dom_event_unobservable"

    feedback = annotate_event_capture(
        EventCapture(events=[]),
        filter_key="toast_notifications",
    )
    assert feedback.matched_expected is True


def test_uid_scoping_prefers_matching_events():
    capture = event_capture_from_drain_payload(
        {
            "events": [
                {"index": 0, "type": "click", "targetAuditUid": "u1"},
                {"index": 1, "type": "scroll", "targetAuditUid": "u2"},
            ],
            "end_event_sequence": 2,
        },
        mark=EventWindowMark(event_sequence=0),
        filter_key="button_click",
        target_audit_uid="u1",
    )
    assert capture.matched_expected is True
    assert capture.event_count == 2  # full list retained; scoping used for match only
    # Match uses scoped click
    assert capture.miss_reason == ""


def test_event_capture_from_drain_filters_by_mark():
    # Drain JS filters; parser trusts payload.
    capture = event_capture_from_drain_payload(
        {
            "events": [{"index": 5, "type": "change"}],
            "end_event_sequence": 6,
        },
        mark=EventWindowMark(event_sequence=5),
        filter_key="text_input",
    )
    assert capture.event_count == 1
    assert "change" in capture.expected_types or "input" in capture.expected_types
    assert capture.matched_expected is True


def test_cdp_event_hooks_included_when_enabled(monkeypatch):
    monkeypatch.setenv("AUDIT_EVENT_COLLECTOR", "true")
    scripts = cdp_runtime._event_collector_hooks()
    assert scripts
    assert EVENT_COLLECTOR_HOOK_SCRIPT in scripts


def test_cdp_event_hooks_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_EVENT_COLLECTOR", "0")
    # env_defaults reads at call time
    from env_defaults import env_audit_event_collector_enabled

    assert env_audit_event_collector_enabled() is False
    scripts = cdp_runtime._event_collector_hooks()
    assert scripts == []


def test_evidence_window_embeds_events():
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
        events={
            "event_count": 1,
            "types_seen": ["click"],
            "matched_expected": True,
            "events": [{"type": "click"}],
        },
    )
    assert window["matched"] is True
    assert window["events"]["event_count"] == 1


def test_event_collector_js_snippets():
    assert EVENT_CAPTURE_GLOBAL in EventCollector.DRAIN_JS
    assert EVENT_SEQUENCE_GLOBAL in EventCollector.MARK_JS
    assert "__xdrEventCollectorResync" in EventCollector.RESYNC_JS


def test_drain_event_capture_exported():
    assert callable(getattr(cdp_runtime, "drain_event_capture", None))

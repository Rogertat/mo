"""Phase 5 — Tag Scan trigger inference, fail-closed matching, round-trip labels."""

from __future__ import annotations

from core.audit.tag_scan.schemas import LaunchRuleComponent, LaunchRuleDetail
from core.audit.tag_scan.xdr_mapper import (
    TRIGGER_MATCH,
    TRIGGER_NO_MATCH,
    TRIGGER_UNVERIFIABLE,
    _draft_trigger_label,
    _infer_rule_trigger_kinds,
    _score_rule_match,
    _trigger_matches,
    map_launch_parse_to_xdr,
)
from core.platform.launch.trigger_types import (
    DRAFT_TRIGGER_LABELS,
    canonicalize_trigger_type,
)


def _hover_rule() -> LaunchRuleDetail:
    return LaunchRuleDetail(
        rule_id="RL-hover",
        name="Nav Hover Open",
        events=[
            LaunchRuleComponent(
                component_type="event",
                module_path="core/src/lib/events/mouseover.js",
                delegate_id="core::events::hover",
                settings_summary={"elementSelector": "nav .menu"},
            )
        ],
        actions=[
            LaunchRuleComponent(
                component_type="action",
                module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                settings_summary={"type": "link"},
                is_send_beacon=True,
            )
        ],
    )


def test_hover_rule_trigger_kind_inferred():
    kinds = _infer_rule_trigger_kinds(_hover_rule())
    assert "hover" in kinds
    assert kinds & {"hover", "mouseover"}


def test_all_draft_labels_round_trip():
    samples = [
        "Pageload",
        "Page Load",
        "Click",
        "Scroll",
        "Submit",
        "Focus",
        "Blur",
        "Change",
        "Hover",
        "mouseover",
        "mouse enter",
        "Form Field",
        "Media",
        "Viewport",
        "Time On Page",
        "Direct Call",
        "Data Element Change",
        "History Change",
        "libraryLoaded",
        "domReady",
        "unknown-garbage-trigger",
        "",
    ]
    for raw in samples:
        label = _draft_trigger_label(raw)
        assert canonicalize_trigger_type(label) is not None, (raw, label)
    for canonical, label in DRAFT_TRIGGER_LABELS.items():
        assert canonicalize_trigger_type(label) == canonical


def test_unknown_expected_trigger_is_unverifiable_not_match():
    state = _trigger_matches(None, {"click", "scroll"}, set())
    assert state == TRIGGER_UNVERIFIABLE
    state = _trigger_matches("not_a_real_trigger", {"click"}, set())
    # canonicalize already None before call — simulate via None expected
    assert _trigger_matches(None, {"click"}, set(), raw_expected="Weird Trigger") == (
        TRIGGER_UNVERIFIABLE
    )
    assert _trigger_matches("click", {"click"}, set()) == TRIGGER_MATCH
    assert _trigger_matches("hover", {"hover"}, set()) == TRIGGER_MATCH
    assert _trigger_matches("scroll", {"custom_code"}, set()) == TRIGGER_NO_MATCH


def test_custom_code_scroll_requires_scroll_tokens():
    empty_code = LaunchRuleDetail(
        rule_id="RL-scroll-empty",
        name="Scroll Depth",
        has_custom_code=True,
        events=[
            LaunchRuleComponent(
                component_type="event",
                module_path="core/src/lib/events/custom-code.js",
                settings_summary={"source": "function(){}"},
                is_custom_code=True,
            )
        ],
        actions=[
            LaunchRuleComponent(
                component_type="action",
                module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                is_send_beacon=True,
            )
        ],
    )
    with_tokens = LaunchRuleDetail(
        rule_id="RL-scroll-tokens",
        name="Scroll Depth Tracking",
        has_custom_code=True,
        events=[
            LaunchRuleComponent(
                component_type="event",
                module_path="core/src/lib/events/custom-code.js",
                settings_summary={
                    "source": "window.addEventListener('scroll', function(){ s.tl(); });"
                },
                is_custom_code=True,
            )
        ],
        actions=[
            LaunchRuleComponent(
                component_type="action",
                module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                settings_summary={"events": "event50"},
                is_send_beacon=True,
            )
        ],
    )

    empty_score = _score_rule_match(
        empty_code,
        expected_trigger="scroll",
        search_terms={"event50"},
        datalayer_event_name="",
    )
    assert empty_score["mapped"] is False
    assert empty_score["custom_code_scroll_soft"] is False

    soft = _score_rule_match(
        with_tokens,
        expected_trigger="scroll",
        search_terms={"event50"},
        datalayer_event_name="",
    )
    assert soft["custom_code_scroll_soft"] is True
    assert soft["mapped"] is False  # WARN-level only
    assert soft["considered"] is True

    from core.audit.tag_scan.schemas import LaunchParseResult

    result = map_launch_parse_to_xdr(
        LaunchParseResult(rule_details=[with_tokens]),
        [
            {
                "xdr_item": "event50",
                "event_name": "event50",
                "event_trigger_type": "Scroll",
            }
        ],
    )
    assert result.items[0].classification == "ambiguous"
    assert result.items[0].reason_code == "custom_code_scroll_token_match"

"""Phase 5 — structured event-name matching (no blob substring wildcards)."""

from __future__ import annotations

from core.audit.tag_scan.schemas import (
    LaunchParseResult,
    LaunchRuleComponent,
    LaunchRuleDetail,
)
from core.audit.tag_scan.xdr_mapper import (
    _expectation_search_terms,
    _score_rule_match,
    map_launch_parse_to_xdr,
)


def _rules_container() -> list[LaunchRuleDetail]:
    """Ten rules — only a few have explicit click event fields / click names."""
    rules: list[LaunchRuleDetail] = []
    for i in range(8):
        rules.append(
            LaunchRuleDetail(
                rule_id=f"RL-generic-{i}",
                name=f"Generic Rule {i}",
                events=[
                    LaunchRuleComponent(
                        component_type="event",
                        module_path="core/src/lib/events/library-loaded.js",
                        settings_summary={"scope": "all"},
                    )
                ],
                actions=[
                    LaunchRuleComponent(
                        component_type="action",
                        module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                        settings_summary={"type": "page", "trackerProperties": {"pageName": f"p{i}"}},
                        is_send_beacon=True,
                    )
                ],
            )
        )
    rules.append(
        LaunchRuleDetail(
            rule_id="RL-click-named",
            name="Primary CTA Click Tracker",
            events=[
                LaunchRuleComponent(
                    component_type="event",
                    module_path="core/src/lib/events/click.js",
                    settings_summary={"elementSelector": "[data-cta]"},
                )
            ],
            actions=[
                LaunchRuleComponent(
                    component_type="action",
                    module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                    settings_summary={
                        "type": "link",
                        "trackerProperties": {"events": "event12", "linkName": "CTA Click"},
                    },
                    is_send_beacon=True,
                )
            ],
        )
    )
    rules.append(
        LaunchRuleDetail(
            rule_id="RL-hover",
            name="Menu Hover",
            events=[
                LaunchRuleComponent(
                    component_type="event",
                    module_path="core/src/lib/events/mouseover.js",
                    settings_summary={},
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
    )
    return rules


def test_generic_metric_name_does_not_match_all_rules():
    parse = LaunchParseResult(rule_details=_rules_container())
    expectation = {
        "xdr_item": "Click",
        "event_name": "Click",
        "event_trigger_type": "Click",
    }
    result = map_launch_parse_to_xdr(parse, [expectation])
    assert len(result.items) == 1
    item = result.items[0]
    # Must not map every rule; at most the click-named rule is considered.
    assert item.classification in {"mapped", "ambiguous"}
    assert item.matched_rule_id == "RL-click-named"

    # Scoring across the container: only rules with click fields/name should hit.
    terms = _expectation_search_terms("Click", "")
    hits = []
    for rule in parse.rule_details:
        score = _score_rule_match(
            rule,
            expected_trigger="click",
            search_terms=terms,
            datalayer_event_name="",
        )
        if score["event_name_match"]:
            hits.append(rule.rule_id)
    assert hits == ["RL-click-named"]


def test_min_term_length_enforced():
    terms = _expectation_search_terms("CTA", "ab")
    assert terms == set()  # both < 4
    terms = _expectation_search_terms("Click", "pageLoad")
    assert terms == {"click", "pageload"}


def test_match_field_recorded_in_evidence():
    parse = LaunchParseResult(
        rule_details=[
            LaunchRuleDetail(
                rule_id="RL-dl",
                name="All Pages - Page View",
                events=[
                    LaunchRuleComponent(
                        component_type="event",
                        module_path="gcoe-adobe-client-data-layer/src/lib/events/datalayerPushListener.js",
                        settings_summary={"eventKey": "pageLoad", "method": "specificEvent"},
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
        ]
    )
    result = map_launch_parse_to_xdr(
        parse,
        [
            {
                "xdr_item": "event40",
                "event_name": "event40",
                "datalayer_event_name": "pageLoad",
                "event_trigger_type": "Pageload",
            }
        ],
    )
    item = result.items[0]
    assert item.classification == "mapped"
    assert item.observed.get("event_match_field") in {"event_key", "event_field"}
    assert item.observed.get("trigger_resolution") == "match"
    assert item.observed.get("event_match_term")

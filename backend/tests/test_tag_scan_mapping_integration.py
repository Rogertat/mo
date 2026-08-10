"""Phase 5 integration — Launch container fixture + XDR expectations verdicts."""

from __future__ import annotations

from core.audit.tag_scan.schemas import (
    LaunchParseResult,
    LaunchRuleComponent,
    LaunchRuleDetail,
)
from core.audit.tag_scan.xdr_mapper import map_launch_parse_to_xdr


FIXTURE_PARSE = LaunchParseResult(
    artifact_url="https://assets.adobedtm.com/launch-PHASE5-development.min.js",
    rule_details=[
        LaunchRuleDetail(
            rule_id="RL-click",
            name="CTA Click - Global",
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
                        "trackerProperties": {"events": "event41", "linkName": "CTA Click"},
                    },
                    is_send_beacon=True,
                )
            ],
        ),
        LaunchRuleDetail(
            rule_id="RL-hover",
            name="Nav Hover",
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
                    settings_summary={"trackerProperties": {"events": "event70"}},
                    is_send_beacon=True,
                )
            ],
        ),
        LaunchRuleDetail(
            rule_id="RL-scroll",
            name="Scroll Depth",
            has_custom_code=True,
            events=[
                LaunchRuleComponent(
                    component_type="event",
                    module_path="core/src/lib/events/custom-code.js",
                    settings_summary={
                        "source": "document.addEventListener('scroll', onScrollDepth);"
                    },
                    is_custom_code=True,
                )
            ],
            actions=[
                LaunchRuleComponent(
                    component_type="action",
                    module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                    settings_summary={"trackerProperties": {"events": "event50"}},
                    is_send_beacon=True,
                )
            ],
        ),
        LaunchRuleDetail(
            rule_id="RL-page",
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
                    settings_summary={"type": "page"},
                    is_send_beacon=True,
                )
            ],
        ),
    ],
)


def test_tag_scan_mapping_integration_verdicts():
    expectations = [
        {
            "xdr_item": "event41",
            "event_name": "event41",
            "event_trigger_type": "Click",
        },
        {
            "xdr_item": "event70",
            "event_name": "event70",
            "event_trigger_type": "Hover",
        },
        {
            "xdr_item": "event50",
            "event_name": "event50",
            "event_trigger_type": "Scroll",
        },
        {
            "xdr_item": "event40",
            "event_name": "event40",
            "datalayer_event_name": "pageLoad",
            "event_trigger_type": "Pageload",
        },
        {
            "xdr_item": "event99",
            "event_name": "event99",
            "event_trigger_type": "Submit",
        },
        {
            "xdr_item": "mystery",
            "event_name": "event41",
            "event_trigger_type": "NotARealTrigger",
        },
    ]
    result = map_launch_parse_to_xdr(FIXTURE_PARSE, expectations)
    by_xdr = {item.xdr_item: item for item in result.items}

    assert by_xdr["event41"].classification == "mapped"
    assert by_xdr["event41"].matched_rule_id == "RL-click"
    assert by_xdr["event41"].observed.get("event_match_field")

    assert by_xdr["event70"].classification == "mapped"
    assert by_xdr["event70"].matched_rule_id == "RL-hover"

    # Custom-code scroll with tokens → WARN, never mapped
    assert by_xdr["event50"].classification == "ambiguous"
    assert by_xdr["event50"].reason_code == "custom_code_scroll_token_match"

    assert by_xdr["event40"].classification == "mapped"
    assert by_xdr["event40"].matched_rule_id == "RL-page"

    assert by_xdr["event99"].classification == "missing"

    assert by_xdr["mystery"].classification == "ambiguous"
    assert by_xdr["mystery"].reason_code == "trigger_unverifiable"
    assert "canonicalized" in str(by_xdr["mystery"].observed.get("trigger_unverifiable_detail") or "")

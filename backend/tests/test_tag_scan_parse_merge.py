"""Unit tests for Tag Scan multi-artifact parse merge."""

from __future__ import annotations

from core.audit.tag_scan.parse_merge import (
    merge_gtm_parse_results,
    merge_launch_parse_results,
)
from core.audit.tag_scan.schemas import (
    GtmParseResult,
    GtmTagDetail,
    GtmTriggerDetail,
    LaunchParseResult,
    LaunchRuleDetail,
)


def _gtm(
    *,
    parse_status: str,
    tags: list[GtmTagDetail],
    artifact_url: str = "https://example.com/a.js",
    warnings: list[str] | None = None,
    triggers: list[GtmTriggerDetail] | None = None,
) -> GtmParseResult:
    return GtmParseResult(
        parser_version="gtm-1.0",
        artifact_url=artifact_url,
        container_id="GTM-DEMO",
        parse_status=parse_status,
        warnings=list(warnings or []),
        tag_details=tags,
        trigger_details=list(triggers or []),
        counts={"tags": len(tags), "triggers": len(triggers or []), "variables": 0, "rules": 0},
    )


def _launch(
    *,
    parse_status: str,
    rules: list[LaunchRuleDetail],
    artifact_url: str = "https://assets.adobedtm.com/a.js",
    warnings: list[str] | None = None,
) -> LaunchParseResult:
    return LaunchParseResult(
        parser_version="launch-1.0",
        artifact_url=artifact_url,
        parse_status=parse_status,
        warnings=list(warnings or []),
        rule_details=rules,
        counts={"rule_details": len(rules), "rules": 0},
    )


class TestMergeGtmParseResults:
    def test_single_item_identity(self):
        only = _gtm(
            parse_status="complete",
            tags=[GtmTagDetail(tag_id="10", name="Page Load", function="__gaawe")],
        )
        assert merge_gtm_parse_results([only]) is only

    def test_unions_tag_details_by_id(self):
        first = _gtm(
            parse_status="partial",
            tags=[GtmTagDetail(tag_id="10", name="Loader Tag", function="__html")],
            warnings=["thin_loader"],
        )
        second = _gtm(
            parse_status="complete",
            tags=[
                GtmTagDetail(tag_id="10", name="Page Load", function="__gaawe", event_name="pageLoad"),
                GtmTagDetail(tag_id="11", name="Click", function="__gaawe"),
            ],
            artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO",
            warnings=["opaque_html"],
        )
        merged = merge_gtm_parse_results([first, second])
        ids = {tag.tag_id for tag in merged.tag_details}
        assert ids == {"10", "11"}
        richer = next(tag for tag in merged.tag_details if tag.tag_id == "10")
        assert richer.name == "Page Load"
        assert richer.function == "__gaawe"
        assert merged.counts["tags"] == 2
        assert "thin_loader" in merged.warnings
        assert "opaque_html" in merged.warnings

    def test_prefers_complete_parse_status(self):
        failed = _gtm(parse_status="failed", tags=[], warnings=["empty"])
        complete = _gtm(
            parse_status="complete",
            tags=[GtmTagDetail(tag_id="1", name="A", function="__ua")],
        )
        merged = merge_gtm_parse_results([failed, complete])
        assert merged.parse_status == "complete"
        assert merged.parser_version == "gtm-1.0"
        assert merged.artifact_url == complete.artifact_url


class TestMergeLaunchParseResults:
    def test_single_item_identity(self):
        only = _launch(
            parse_status="complete",
            rules=[LaunchRuleDetail(rule_id="RL-1", name="Page View")],
        )
        assert merge_launch_parse_results([only]) is only

    def test_unions_rule_details_by_id(self):
        first = _launch(
            parse_status="partial",
            rules=[LaunchRuleDetail(rule_id="RL-1", name="Loader")],
            warnings=["no_structured_rules_recovered"],
        )
        second = _launch(
            parse_status="complete",
            rules=[
                LaunchRuleDetail(rule_id="RL-1", name="All Pages - Page View"),
                LaunchRuleDetail(rule_id="RL-2", name="CTA Click"),
            ],
        )
        merged = merge_launch_parse_results([first, second])
        names = {rule.name for rule in merged.rule_details}
        assert "All Pages - Page View" in names
        assert "CTA Click" in names
        assert merged.parse_status == "complete"
        assert merged.counts["rule_details"] == 2
        assert "no_structured_rules_recovered" in merged.warnings

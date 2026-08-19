"""Unit tests for Launch Tag Scan XDR mapping."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core.audit.tag_scan.schemas import (
    AepConfigSignal,
    AepEventMarker,
    AepParseResult,
    DiscoveredArtifact,
    DiscoveryResult,
    FetchResult,
    FetchedArtifact,
    GtmParseResult,
    GtmTagDetail,
    GtmTriggerDetail,
    LaunchParseResult,
    LaunchRuleComponent,
    LaunchRuleDetail,
)
from core.audit.tag_scan.xdr_mapper import (
    build_coverage_summary,
    build_observed_inventory_mapping,
    build_tag_scan_coverage_summary,
    determine_completeness_status,
    determine_tag_scan_completeness_status,
    load_aep_xdr_expectations,
    load_gtm_xdr_expectations,
    load_launch_xdr_expectations,
    load_project_xdr_expectations,
    map_aep_parse_to_xdr,
    map_gtm_parse_to_xdr,
    map_launch_parse_to_xdr,
)

SAMPLE_PROJECT_DATA = {
    "goals": [
        {
            "goal_id": 6,
            "goal_name": "Conversion",
            "kpi_categories": [
                {
                    "kpi_category_id": 2,
                    "kpi_category_name": "Conversion",
                    "kpis": [
                        {
                            "kpi_id": 9,
                            "kpi_name": "Conversion Rate",
                            "metrics": [
                                {
                                    "metric_id": 10,
                                    "metric_name": "Form Loaded",
                                    "events": [
                                        {
                                            "event_id": 1,
                                            "event_name": "event40",
                                            "event_trigger_type": "Pageload",
                                            "datalayer_event_name": "pageLoad",
                                        }
                                    ],
                                },
                                {
                                    "metric_id": 11,
                                    "metric_name": "CTA Click",
                                    "events": [
                                        {
                                            "event_id": 2,
                                            "event_name": "event41",
                                            "event_trigger_type": "Click",
                                        }
                                    ],
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]
}

SAMPLE_PARSE = LaunchParseResult(
    artifact_url="https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js",
    rule_details=[
        LaunchRuleDetail(
            rule_id="RL-page-view",
            name="All Pages - Page View",
            events=[
                LaunchRuleComponent(
                    component_type="event",
                    module_path="gcoe-adobe-client-data-layer/src/lib/events/datalayerPushListener.js",
                    settings_summary={
                        "scope": "all",
                        "method": "specificEvent",
                        "eventKey": "pageLoad",
                    },
                )
            ],
            actions=[
                LaunchRuleComponent(
                    component_type="action",
                    module_path="adobe-analytics/src/lib/actions/setVariables.js",
                    settings_summary={"trackerProperties": {"pageName": "%Page Name%"}},
                ),
                LaunchRuleComponent(
                    component_type="action",
                    module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                    settings_summary={"type": "page"},
                    is_send_beacon=True,
                ),
            ],
        ),
        LaunchRuleDetail(
            rule_id="RL-cta-click",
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
                    settings_summary={"type": "link"},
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
                    settings_summary={"source": "function(){}"},
                    is_custom_code=True,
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
        ),
    ],
)


class TestLoadLaunchXdrExpectations:
    def test_flattens_goals_tree(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        assert len(expectations) == 2
        assert expectations[0]["event_name"] == "event40"
        assert expectations[0]["datalayer_event_name"] == "pageLoad"
        assert expectations[0]["metric_name"] == "Form Loaded"
        assert expectations[1]["event_trigger_type"] == "Click"

    def test_empty_project_data(self):
        assert load_launch_xdr_expectations(None) == []
        assert load_launch_xdr_expectations({}) == []


class TestObservedInventoryWithoutXdr:
    def test_launch_empty_expectations_emits_observed_rules(self):
        result = map_launch_parse_to_xdr(SAMPLE_PARSE, [])
        assert len(result.items) == len(SAMPLE_PARSE.rule_details)
        assert all(item.reason_code == "no_xdr_expectations" for item in result.items)
        assert all(item.classification == "observed" for item in result.items)
        assert result.counts["observed"] == len(SAMPLE_PARSE.rule_details)
        assert result.items[0].matched_rule_id == SAMPLE_PARSE.rule_details[0].rule_id

    def test_gtm_empty_expectations_emits_observed_tags(self):
        result = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, [])
        assert len(result.items) == len(SAMPLE_GTM_PARSE.tag_details)
        assert result.items[0].reason_code == "no_xdr_expectations"
        assert result.items[0].classification == "observed"

    def test_aep_empty_expectations_emits_interaction_type_from_marker(self):
        aep_parse = AepParseResult(
            deployment_pattern="launch_hosted",
            event_markers=[
                AepEventMarker(
                    marker_id="RL-click",
                    name="AEP.store_View Deals",
                    event_type="click",
                    source="launch_rule",
                ),
                AepEventMarker(
                    marker_id="RL-page",
                    name="AEP Heal - Page View sendEvent",
                    event_type="libraryLoaded",
                    source="launch_rule",
                ),
                AepEventMarker(
                    marker_id="RL-dl",
                    name="AEP Page View",
                    datalayer_event_name="pageLoad",
                    source="launch_rule",
                ),
            ],
        )
        result = map_aep_parse_to_xdr(aep_parse, [])
        assert len(result.items) == 3
        assert result.items[0].interaction_type == "click"
        assert result.items[1].interaction_type == "libraryLoaded"
        assert result.items[2].interaction_type == "pageLoad"
        assert all(item.reason_code == "no_xdr_expectations" for item in result.items)
        assert all(item.classification == "observed" for item in result.items)

    def test_placeholder_when_no_observed_artifacts(self):
        empty = LaunchParseResult(parse_status="complete", rule_details=[])
        result = build_observed_inventory_mapping(platform="launch", launch_parse=empty)
        assert len(result.items) == 1
        assert result.items[0].item_id == "xdr_blueprint_missing"
        assert result.items[0].reason_code == "no_xdr_expectations"
        assert result.items[0].classification == "observed"

    def test_draft_blueprint_from_launch_inventory(self):
        from core.audit.tag_scan.xdr_mapper import build_draft_blueprint_from_parse

        draft = build_draft_blueprint_from_parse(
            platform="launch",
            launch_parse=SAMPLE_PARSE,
            project_title="Demo",
            project_domain="https://example.com",
        )
        assert draft is not None
        assert draft["draft_meta"]["metric_count"] == 3
        metrics = draft["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"]
        assert metrics[0]["events"][0]["datalayer_event_name"] == "pageLoad"
        assert metrics[0]["events"][0]["event_trigger_type"] == "Pageload"

    def test_inventory_only_completeness_is_awaiting_blueprint(self):
        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, [])
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch"],
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )
        fetch = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js",
                    status="fetched",
                    platform="adobe_launch",
                )
            ]
        )
        status = determine_completeness_status(
            discovery,
            fetch,
            SAMPLE_PARSE,
            mapping,
        )
        assert status == "awaiting_blueprint"

    def test_observed_inventory_scores_as_full_pass(self):
        from core.audit.tag_scan.xdr_mapper import calculate_tag_scan_health_score

        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, [])
        score = calculate_tag_scan_health_score(mapping)
        assert score["passed_scenarios"] == len(mapping.items)
        assert score["failed_scenarios"] == 0
        assert score["health_score"] == 100

    def test_observed_inventory_becomes_diagnostic_scenarios(self):
        from core.audit.tag_scan.xdr_mapper import (
            tag_scan_classification_to_issue_type,
            tag_scan_mapping_to_scenario_results,
            tag_scan_scenarios_from_audit,
        )

        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, [])
        rows = tag_scan_mapping_to_scenario_results(
            mapping, source_url="https://example.com/"
        )
        assert rows
        assert all(row["status"] == "PASS" for row in rows)
        assert all(row["issue_type"] == "Observed" for row in rows)
        assert all(row["source_url"] == "https://example.com/" for row in rows)
        assert tag_scan_classification_to_issue_type("observed") == "Observed"

        audit = SimpleNamespace(
            url="https://example.com/",
            evidence_summary={"scan_type": "tag_scan"},
            technical_details={
                "scan_type": "tag_scan",
                "tag_scan": {"mapping": mapping.model_dump()},
            },
        )
        from_audit = tag_scan_scenarios_from_audit(audit)
        assert len(from_audit) == len(rows)

    def test_mixed_mapping_uses_prd_weighted_points(self):
        from core.audit.tag_scan.schemas import XdrMappingItem, XdrMappingResult
        from core.audit.tag_scan.xdr_mapper import (
            calculate_tag_scan_health_score,
            tag_scan_classification_to_status,
        )

        assert tag_scan_classification_to_status("mapped") == "PASS"
        assert tag_scan_classification_to_status("observed") == "PASS"
        assert tag_scan_classification_to_status("missing") == "FAIL"
        assert tag_scan_classification_to_status("ambiguous") == "WARN"

        mapping = XdrMappingResult(
            platform="launch",
            items=[
                XdrMappingItem(
                    item_id="1",
                    interaction_type="pageload",
                    tracking_event="a",
                    classification="mapped",
                ),
                XdrMappingItem(
                    item_id="2",
                    interaction_type="click",
                    tracking_event="b",
                    classification="missing",
                ),
                XdrMappingItem(
                    item_id="3",
                    interaction_type="scroll",
                    tracking_event="c",
                    classification="observed",
                ),
                XdrMappingItem(
                    item_id="4",
                    interaction_type="form",
                    tracking_event="d",
                    classification="ambiguous",
                ),
            ],
            counts={
                "mapped": 1,
                "missing": 1,
                "ambiguous": 1,
                "unsupported": 0,
                "not_applicable": 0,
                "observed": 1,
            },
        )
        score = calculate_tag_scan_health_score(mapping)
        assert score["passed_scenarios"] == 2
        assert score["failed_scenarios"] == 1
        assert score["warning_scenarios"] == 1
        # PRD: PASS=1, WARN=0.5, FAIL=0 across weighted categories — not flat 50%.
        assert score["health_score"] > 0
        assert score["health_score"] != 50
        assert "category_scores" in score
        assert score["category_scores"]


class TestMapLaunchParseToXdr:
    def test_maps_pageload_datalayer_event(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        pageload = expectations[0]
        result = map_launch_parse_to_xdr(SAMPLE_PARSE, [pageload])
        assert result.items[0].classification == "mapped"
        assert result.items[0].matched_rule_id == "RL-page-view"

    def test_click_without_event_name_is_ambiguous(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        click = expectations[1]
        result = map_launch_parse_to_xdr(SAMPLE_PARSE, [click])
        assert result.items[0].classification == "ambiguous"
        assert result.items[0].matched_rule_id == "RL-cta-click"

    def test_missing_expectation(self):
        expectation = {
            "xdr_item": "event99",
            "event_name": "event99",
            "event_trigger_type": "Submit",
        }
        result = map_launch_parse_to_xdr(SAMPLE_PARSE, [expectation])
        assert result.items[0].classification == "missing"

    def test_scroll_custom_code_without_tokens_is_missing(self):
        expectation = {
            "xdr_item": "event50",
            "event_name": "event50",
            "event_trigger_type": "Scroll",
        }
        result = map_launch_parse_to_xdr(SAMPLE_PARSE, [expectation])
        # Empty custom-code source must not wildcard-match scroll.
        assert result.items[0].classification == "missing"


class TestCoverageAndCompleteness:
    def _discovery(self) -> DiscoveryResult:
        return DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["adobe_launch"],
            artifacts=[
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )

    def _fetch(self) -> FetchResult:
        return FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://assets.adobedtm.com/launch-ENDEMO123456-development.min.js",
                    status="fetched",
                    platform="adobe_launch",
                )
            ]
        )

    def test_build_coverage_summary(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, expectations)
        summary = build_coverage_summary(
            self._discovery(),
            self._fetch(),
            SAMPLE_PARSE,
            mapping,
        )
        assert summary["scan_type"] == "tag_scan"
        assert summary["launch_rules_found"] == 3
        assert summary["gtm_tags_found"] is None
        assert summary["exact_validation_run"] is False
        assert summary["xdr_items_mapped"] == 1
        assert summary["xdr_items_ambiguous"] == 1

    def test_determine_completeness_status_partial_with_ambiguity(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, expectations)
        status = determine_completeness_status(
            self._discovery(),
            self._fetch(),
            SAMPLE_PARSE,
            mapping,
        )
        assert status == "partial"

    def test_determine_completeness_status_failed_without_fetch(self):
        expectations = load_launch_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_launch_parse_to_xdr(SAMPLE_PARSE, expectations)
        status = determine_completeness_status(
            self._discovery(),
            FetchResult(),
            SAMPLE_PARSE,
            mapping,
        )
        assert status == "failed"


SAMPLE_GTM_PARSE = GtmParseResult(
    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123",
    container_id="GTM-DEMO123",
    parse_status="complete",
    tag_details=[
        GtmTagDetail(
            tag_id="10",
            name="pageLoad",
            function="__gaawe",
            event_name="pageLoad",
            is_page_view=True,
            is_ga4_event=True,
            trigger_ids=["1"],
        ),
        GtmTagDetail(
            tag_id="11",
            name="signup_click",
            function="__gaawe",
            event_name="signup_click",
            is_ga4_event=True,
            trigger_ids=["2"],
        ),
        GtmTagDetail(
            tag_id="12",
            function="__html",
            has_custom_code=True,
            disposition="ambiguous",
        ),
    ],
    trigger_details=[
        GtmTriggerDetail(
            trigger_id="1",
            trigger_type="pageload",
            event_name="pageLoad",
        ),
        GtmTriggerDetail(
            trigger_id="2",
            trigger_type="click",
            event_name="signup",
        ),
    ],
)


class TestMapGtmParseToXdr:
    def test_maps_pageload_event(self):
        expectations = load_gtm_xdr_expectations(SAMPLE_PROJECT_DATA)
        pageload = expectations[0]
        result = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, [pageload])
        assert result.platform == "gtm"
        assert result.items[0].classification == "mapped"
        assert result.items[0].matched_rule_id == "10"

    def test_maps_signup_click_event(self):
        expectation = {
            "xdr_item": "signup_click",
            "event_name": "signup_click",
            "event_trigger_type": "Click",
        }
        result = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, [expectation])
        assert result.items[0].classification == "mapped"
        assert result.items[0].matched_rule_id == "11"

    def test_click_without_matching_identifier_is_missing(self):
        expectations = load_gtm_xdr_expectations(SAMPLE_PROJECT_DATA)
        click = expectations[1]
        result = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, [click])
        assert result.items[0].classification in {"missing", "ambiguous"}

    def test_missing_expectation(self):
        expectation = {
            "xdr_item": "event99",
            "event_name": "event99",
            "event_trigger_type": "Submit",
        }
        result = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, [expectation])
        assert result.items[0].classification == "missing"


class TestGtmCoverageAndCompleteness:
    def _discovery(self) -> DiscoveryResult:
        return DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                )
            ],
        )

    def _fetch(self) -> FetchResult:
        return FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123",
                    status="fetched",
                    platform="gtm",
                )
            ]
        )

    def test_build_gtm_coverage_summary(self):
        expectations = load_gtm_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, expectations)
        summary = build_tag_scan_coverage_summary(
            self._discovery(),
            self._fetch(),
            mapping,
            gtm_parse=SAMPLE_GTM_PARSE,
        )
        assert summary["gtm_tags_found"] == 3
        assert summary["launch_rules_found"] is None

    def test_gtm_partial_when_parser_has_warnings(self):
        expectations = load_gtm_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_gtm_parse_to_xdr(SAMPLE_GTM_PARSE, expectations)
        partial_parse = SAMPLE_GTM_PARSE.model_copy(
            update={"parse_status": "partial", "warnings": ["gtm_opaque_tag_function:12"]}
        )
        status = determine_tag_scan_completeness_status(
            self._discovery(),
            self._fetch(),
            mapping,
            platform="gtm",
            gtm_parse=partial_parse,
        )
        assert status == "partial"


class TestLoadProjectXdrExpectations:
    def test_loads_from_project_row(self):
        session = MagicMock()
        row = MagicMock()
        row.project_data = SAMPLE_PROJECT_DATA

        with patch(
            "db.query.project_queries.get_complete_details_by_project",
            return_value=row,
        ):
            expectations = load_project_xdr_expectations(session, 42)

        assert len(expectations) == 2
        assert expectations[0]["event_name"] == "event40"


SAMPLE_AEP_PARSE = AepParseResult(
    deployment_pattern="launch_hosted",
    datastream_id="11111111-2222-3333-4444-555555555555",
    artifact_urls=["https://assets.adobedtm.com/launch-AEPDEMO123456-production.min.js"],
    event_markers=[
        AepEventMarker(
            marker_id="RL-aep-page",
            name="AEP Page View",
            xdm_event_type="web.webPageDetails.pageViews",
            datalayer_event_name="pageLoad",
            source="launch_rule",
            disposition="discovered",
        ),
        AepEventMarker(
            marker_id="RL-aep-click",
            name="AEP CTA Click",
            xdm_event_type="web.webinteraction.linkClicks",
            source="launch_rule",
            disposition="discovered",
        ),
        AepEventMarker(
            marker_id="RL-aep-opaque",
            name="AEP Custom Runtime",
            source="launch_rule",
            disposition="ambiguous",
            has_custom_code=True,
        ),
    ],
    config_signals=[
        AepConfigSignal(
            signal_type="datastream_id",
            value="11111111-2222-3333-4444-555555555555",
        ),
    ],
)


class TestMapAepParseToXdr:
    def test_maps_pageload_event(self):
        expectations = load_aep_xdr_expectations(SAMPLE_PROJECT_DATA)
        pageload = expectations[0]
        result = map_aep_parse_to_xdr(SAMPLE_AEP_PARSE, [pageload])
        assert result.platform == "aep"
        assert result.items[0].classification == "mapped"
        assert result.items[0].matched_rule_id == "RL-aep-page"

    def test_click_without_matching_identifier_is_missing(self):
        expectations = load_aep_xdr_expectations(SAMPLE_PROJECT_DATA)
        click = expectations[1]
        result = map_aep_parse_to_xdr(SAMPLE_AEP_PARSE, [click])
        assert result.items[0].classification in {"missing", "ambiguous"}

    def test_missing_expectation(self):
        expectation = {
            "xdr_item": "event99",
            "event_name": "event99",
            "event_trigger_type": "Submit",
        }
        result = map_aep_parse_to_xdr(SAMPLE_AEP_PARSE, [expectation])
        assert result.items[0].classification == "missing"


class TestAepCoverageAndCompleteness:
    def _discovery(self) -> DiscoveryResult:
        return DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["aep_launch_hosted", "adobe_launch"],
            artifacts=[
                DiscoveredArtifact(
                    platform="aep_launch_hosted",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://example.com",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="adobe_launch",
                    deployment_pattern="launch_hosted",
                    artifact_url="https://assets.adobedtm.com/launch-AEPDEMO123456-production.min.js",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
            ],
        )

    def _fetch(self) -> FetchResult:
        return FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://assets.adobedtm.com/launch-AEPDEMO123456-production.min.js",
                    status="fetched",
                    platform="adobe_launch",
                )
            ]
        )

    def test_build_aep_coverage_summary(self):
        expectations = load_aep_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_aep_parse_to_xdr(SAMPLE_AEP_PARSE, expectations)
        summary = build_tag_scan_coverage_summary(
            self._discovery(),
            self._fetch(),
            mapping,
            aep_parse=SAMPLE_AEP_PARSE,
        )
        assert summary["aep_config_signals_found"] == 1
        assert summary["launch_rules_found"] is None

    def test_aep_partial_when_parser_has_warnings(self):
        expectations = load_aep_xdr_expectations(SAMPLE_PROJECT_DATA)
        mapping = map_aep_parse_to_xdr(SAMPLE_AEP_PARSE, expectations)
        partial_parse = SAMPLE_AEP_PARSE.model_copy(
            update={"parse_status": "partial", "warnings": ["opaque_sendevent_without_xdm_event_type"]}
        )
        status = determine_tag_scan_completeness_status(
            self._discovery(),
            self._fetch(),
            mapping,
            platform="aep",
            aep_parse=partial_parse,
        )
        assert status == "partial"

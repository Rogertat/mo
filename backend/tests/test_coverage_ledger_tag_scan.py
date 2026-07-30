"""TS-1 coverage ledger tests for Tag Scan."""

from __future__ import annotations

from core.audit.coverage import TagScanCoverageLedger
from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
    LaunchParseResult,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.verification_contract import check_tag_scan_ledger_invariants


def _discovery() -> DiscoveryResult:
    return DiscoveryResult(
        source_page_url="https://example.com",
        discovery_method="static_html",
        platforms_detected=["adobe_launch"],
        artifacts=[
            DiscoveredArtifact(
                platform="adobe_launch",
                deployment_pattern="launch_hosted",
                artifact_url="https://assets.adobedtm.com/launch-ABC.min.js",
                source_page_url="https://example.com",
                discovery_method="static_html",
            ),
            DiscoveredArtifact(
                platform="adobe_launch",
                deployment_pattern="launch_hosted",
                artifact_url="https://assets.adobedtm.com/rules-ABC.min.js",
                source_page_url="https://example.com",
                discovery_method="static_html",
            ),
        ],
        static_html_available=True,
    )


def _fetch() -> FetchResult:
    return FetchResult(
        artifacts=[
            FetchedArtifact(
                url="https://assets.adobedtm.com/launch-ABC.min.js",
                status="fetched",
                http_status=200,
                platform="adobe_launch",
            ),
            FetchedArtifact(
                url="https://assets.adobedtm.com/rules-ABC.min.js",
                status="auth_required",
                http_status=403,
                platform="adobe_launch",
                error="HTTP 403",
            ),
        ],
        skipped_urls=[],
    )


def _mapping() -> XdrMappingResult:
    return XdrMappingResult(
        platform="launch",
        items=[
            XdrMappingItem(
                item_id="page_load",
                interaction_type="Pageload",
                tracking_event="pageLoad",
                classification="mapped",
                platform="launch",
            ),
            XdrMappingItem(
                item_id="form_submit",
                interaction_type="Form",
                tracking_event="formSubmit",
                classification="missing",
                platform="launch",
            ),
        ],
        counts={"mapped": 1, "missing": 1},
    )


class TestTagScanCoverageLedger:
    def test_pipeline_records_artifact_xdr_and_parse_rows(self):
        discovery = _discovery()
        fetch = _fetch()
        mapping = _mapping()
        launch_parse = LaunchParseResult(
            parse_status="complete",
            artifact_url="https://assets.adobedtm.com/launch-ABC.min.js",
            rule_details=[],
        )

        ledger = TagScanCoverageLedger.from_pipeline(
            discovery,
            fetch,
            mapping,
            parser_platform="launch",
            launch_parse=launch_parse,
        )
        snapshot = ledger.snapshot()

        item_types = {item.item_type for item in snapshot.items}
        assert "container_artifact" in item_types
        assert "parse_item" in item_types
        assert "xdr_expectation" in item_types
        assert snapshot.row_count >= 5

    def test_build_coverage_summary_from_ledger(self):
        ledger = TagScanCoverageLedger.from_pipeline(
            _discovery(),
            _fetch(),
            _mapping(),
            parser_platform="launch",
            launch_parse=LaunchParseResult(parse_status="partial"),
        )
        summary = ledger.build_coverage_summary(
            _discovery(),
            launch_parse=LaunchParseResult(parse_status="partial"),
        )

        assert summary["scan_type"] == "tag_scan"
        assert summary["container_files_checked"] == 2
        assert summary["container_files_fetched"] == 1
        assert summary["container_files_failed"] == 1
        assert summary["parse_status"] == "partial"
        assert summary["xdr_items_total"] == 2
        assert summary["xdr_items_mapped"] == 1
        assert summary["xdr_items_missing"] == 1
        assert summary["ledger_row_count"] == ledger.snapshot().row_count
        assert summary["exact_validation_run"] is False
        assert len(summary["skipped_items"]) == 1
        assert summary["skipped_items"][0]["reason"] == "auth_required"

    def test_completed_ledger_satisfies_invariants(self):
        ledger = TagScanCoverageLedger.from_pipeline(
            _discovery(),
            _fetch(),
            _mapping(),
            parser_platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        violations = check_tag_scan_ledger_invariants(ledger.snapshot())
        assert violations == []

    def test_fetch_skipped_urls_recorded(self):
        discovery = DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=["gtm"],
            artifacts=[
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-1",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
                DiscoveredArtifact(
                    platform="gtm",
                    deployment_pattern="gtm_container",
                    artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-2",
                    source_page_url="https://example.com",
                    discovery_method="static_html",
                ),
            ],
        )
        fetch = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url="https://www.googletagmanager.com/gtm.js?id=GTM-1",
                    status="fetched",
                    platform="gtm",
                )
            ],
            skipped_urls=["https://www.googletagmanager.com/gtm.js?id=GTM-2"],
        )
        ledger = TagScanCoverageLedger(discovery.source_page_url)
        ledger.record_discovery(discovery)
        ledger.record_fetch(fetch)

        skipped = [
            item
            for item in ledger.items
            if item.disposition == "skipped" and item.reason_code == "fetch_limit"
        ]
        assert len(skipped) == 1

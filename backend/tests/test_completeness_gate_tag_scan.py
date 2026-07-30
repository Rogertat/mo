"""TS-2 completeness gate tests for Tag Scan."""

from __future__ import annotations

from core.audit.coverage.completeness_gate import (
    COMPLETENESS_AWAITING_BLUEPRINT,
    CompletenessGate,
    determine_tag_scan_completeness_status,
)
from core.audit.coverage.tag_scan_ledger import TagScanCoverageLedger
from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
    LaunchParseResult,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.verification_contract import TagScanLedgerItem


def _launch_discovery() -> DiscoveryResult:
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
            )
        ],
    )


def _launch_fetch() -> FetchResult:
    return FetchResult(
        artifacts=[
            FetchedArtifact(
                url="https://assets.adobedtm.com/launch-ABC.min.js",
                status="fetched",
                platform="adobe_launch",
            )
        ]
    )


def _mapped_mapping() -> XdrMappingResult:
    return XdrMappingResult(
        platform="launch",
        items=[
            XdrMappingItem(
                item_id="page_load",
                interaction_type="Pageload",
                tracking_event="pageLoad",
                classification="mapped",
                platform="launch",
            )
        ],
        counts={"mapped": 1},
    )


def _ambiguous_mapping() -> XdrMappingResult:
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
                item_id="custom",
                interaction_type="Click",
                tracking_event="custom",
                classification="ambiguous",
                platform="launch",
            ),
        ],
        counts={"mapped": 1, "ambiguous": 1},
    )


class TestCompletenessGate:
    def test_complete_launch_scan(self):
        result = CompletenessGate.evaluate_tag_scan(
            None,
            _launch_discovery(),
            _launch_fetch(),
            _mapped_mapping(),
            platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        assert result.status == "complete"
        assert result.reason_codes == []
        assert "complete" in result.user_message.lower()

    def test_partial_when_mapping_ambiguous(self):
        result = CompletenessGate.evaluate_tag_scan(
            None,
            _launch_discovery(),
            _launch_fetch(),
            _ambiguous_mapping(),
            platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        assert result.status == "partial"
        assert "unresolved_mapping" in result.reason_codes

    def test_failed_without_fetch(self):
        result = CompletenessGate.evaluate_tag_scan(
            None,
            _launch_discovery(),
            FetchResult(),
            _mapped_mapping(),
            platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        assert result.status == "failed"
        assert "primary_fetch_failed" in result.reason_codes

    def test_awaiting_blueprint_for_inventory_only(self):
        mapping = XdrMappingResult(
            platform="launch",
            items=[
                XdrMappingItem(
                    item_id="rule_1",
                    interaction_type="Pageload",
                    tracking_event="pageLoad",
                    classification="observed",
                    reason_code="no_xdr_expectations",
                    platform="launch",
                )
            ],
            counts={"observed": 1},
        )
        result = CompletenessGate.evaluate_tag_scan(
            None,
            _launch_discovery(),
            _launch_fetch(),
            mapping,
            platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        assert result.status == COMPLETENESS_AWAITING_BLUEPRINT
        assert "no_xdr_expectations" in result.reason_codes

    def test_wrapper_matches_gate_status(self):
        status = determine_tag_scan_completeness_status(
            _launch_discovery(),
            _launch_fetch(),
            _ambiguous_mapping(),
            platform="launch",
            launch_parse=LaunchParseResult(parse_status="complete"),
        )
        assert status == "partial"

    def test_ledger_aware_evaluation_matches_pipeline(self):
        discovery = _launch_discovery()
        fetch = _launch_fetch()
        mapping = _mapped_mapping()
        launch_parse = LaunchParseResult(parse_status="complete")
        ledger = TagScanCoverageLedger.from_pipeline(
            discovery,
            fetch,
            mapping,
            parser_platform="launch",
            launch_parse=launch_parse,
        )
        result = CompletenessGate.evaluate_tag_scan(
            ledger.snapshot(),
            discovery,
            fetch,
            mapping,
            platform="launch",
            launch_parse=launch_parse,
        )
        assert result.status == "complete"

    def test_ledger_invariant_violation_downgrades_complete_to_partial(self):
        discovery = _launch_discovery()
        fetch = _launch_fetch()
        mapping = _mapped_mapping()
        launch_parse = LaunchParseResult(parse_status="complete")
        from core.audit.tag_scan.verification_contract import TagScanLedgerSnapshot

        broken_ledger = TagScanLedgerSnapshot(
            items=[
                TagScanLedgerItem(
                    item_id="chunk:broken",
                    item_type="referenced_chunk",
                    disposition="skipped",
                    reason_code="",
                )
            ]
        )
        result = CompletenessGate.evaluate_tag_scan(
            broken_ledger,
            discovery,
            fetch,
            mapping,
            platform="launch",
            launch_parse=launch_parse,
        )
        assert result.status == "partial"
        assert "ledger_invariant_violation" in result.reason_codes

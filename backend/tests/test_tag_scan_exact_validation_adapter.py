"""Tests for Tag Scan container → ExactValidation adapter (TS-4)."""

from __future__ import annotations

from core.audit.tag_scan.exact_validation_adapter import (
    apply_validation_to_coverage_summary,
    build_container_evidence_payload,
    resolve_tag_scan_validation,
    run_tag_scan_exact_validation,
    tag_scan_validation_not_run,
    validate_tag_scan_mapping,
)
from core.audit.tag_scan.schemas import (
    LaunchParseResult,
    XdrMappingItem,
    XdrMappingResult,
)
from core.audit.tag_scan.xdr_mapper import REASON_NO_XDR_EXPECTATIONS


def _mapping_item(**overrides) -> XdrMappingItem:
    base = {
        "item_id": "metric-1-event-1",
        "tracking_event": "Page Load",
        "interaction_type": "Pageload",
        "platform": "launch",
        "xdr_item": "Page Load",
        "classification": "mapped",
        "confidence": "high",
        "reason_code": "rule_action_chain_match",
        "source_refs": [{"rule_id": "RL123", "artifact_url": "https://example.com/launch.js"}],
        "expected": {"event_name": "event1"},
        "observed": {
            "matched_rule_id": "RL123",
            "matched_rule_name": "Page Load Rule",
        },
        "matched_rule_id": "RL123",
        "matched_rule_name": "Page Load Rule",
    }
    base.update(overrides)
    return XdrMappingItem(**base)


def _mapping(*items: XdrMappingItem) -> XdrMappingResult:
    counts = {
        "mapped": 0,
        "missing": 0,
        "ambiguous": 0,
        "unsupported": 0,
        "not_applicable": 0,
        "observed": 0,
    }
    for item in items:
        key = str(item.classification or "")
        if key in counts:
            counts[key] += 1
    return XdrMappingResult(
        platform="launch",
        items=list(items),
        counts=counts,
    )


class TestValidateTagScanMapping:
    def test_inventory_only_returns_not_run(self):
        mapping = _mapping(
            _mapping_item(
                classification="observed",
                reason_code=REASON_NO_XDR_EXPECTATIONS,
                confidence="high",
                observed={"rule_id": "RL1"},
            )
        )
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "not_run"
        assert result.exact_validation_run is False
        assert result.exact_validation_pass is None
        assert result.issues == []

    def test_empty_mapping_returns_not_run(self):
        result = validate_tag_scan_mapping(_mapping())
        assert result.validation_status == "not_run"
        assert result.exact_validation_run is False

    def test_mapped_item_with_evidence_passes(self):
        mapping = _mapping(_mapping_item())
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "no_issues"
        assert result.exact_validation_run is True
        assert result.exact_validation_pass is True
        assert result.issues == []

    def test_missing_item_reports_issue(self):
        mapping = _mapping(
            _mapping_item(
                classification="missing",
                reason_code="no_matching_launch_rule",
                confidence="high",
                observed={},
                matched_rule_id=None,
                matched_rule_name=None,
            )
        )
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "issues_found"
        assert result.exact_validation_pass is False
        assert len(result.issues) == 1
        assert result.issues[0]["code"] == "xdr_missing_in_container"

    def test_mapped_without_container_reference_reports_issue(self):
        mapping = _mapping(
            _mapping_item(
                observed={},
                matched_rule_id=None,
                matched_rule_name=None,
            )
        )
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "issues_found"
        codes = {issue["code"] for issue in result.issues}
        assert "mapped_without_container_reference" in codes

    def test_low_confidence_mapped_reports_issue(self):
        mapping = _mapping(_mapping_item(confidence="low"))
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "issues_found"
        assert any(
            issue["code"] == "low_confidence_mapping" for issue in result.issues
        )

    def test_ambiguous_and_unsupported_report_issues(self):
        mapping = _mapping(
            _mapping_item(
                classification="ambiguous",
                reason_code="partial_rule_match",
                confidence="low",
            ),
            _mapping_item(
                item_id="metric-2-event-1",
                classification="unsupported",
                reason_code="custom_code_only_match",
                confidence="medium",
            ),
        )
        result = validate_tag_scan_mapping(mapping)
        assert result.validation_status == "issues_found"
        codes = {issue["code"] for issue in result.issues}
        assert "ambiguous_container_mapping" in codes
        assert "unsupported_container_construct" in codes


class TestBuildContainerEvidencePayload:
    def test_includes_mapped_items_and_parse_status(self):
        mapping = _mapping(_mapping_item())
        launch_parse = LaunchParseResult(
            artifact_url="https://assets.adobedtm.com/launch.js",
            parse_status="success",
            rule_details=[],
        )
        payload = build_container_evidence_payload(
            mapping,
            platform="launch",
            launch_parse=launch_parse,
        )
        assert payload["evidence_mode"] == "container_artifact"
        assert payload["platform"] == "launch"
        assert len(payload["mapped_items"]) == 1
        assert payload["container_artifacts"]["adobe_launch"] == launch_parse.artifact_url
        assert payload["parse_status"]["adobe_launch"] == "success"


class TestResolveTagScanValidation:
    def test_assessment_failed_skips_validation(self):
        mapping = _mapping(_mapping_item())
        result = resolve_tag_scan_validation(
            mapping,
            tag_scan_status="launch_assessment_failed",
            platform="launch",
        )
        assert result == tag_scan_validation_not_run()

    def test_failed_parse_skips_validation(self):
        mapping = _mapping(_mapping_item())
        launch_parse = LaunchParseResult(
            artifact_url="https://example.com/launch.js",
            parse_status="failed",
            rule_details=[],
        )
        result = resolve_tag_scan_validation(
            mapping,
            tag_scan_status="launch_assessment_complete",
            platform="launch",
            launch_parse=launch_parse,
        )
        assert result.validation_status == "not_run"
        assert result.exact_validation_run is False


class TestRunTagScanExactValidation:
    def test_run_returns_structured_result(self):
        mapping = _mapping(_mapping_item())
        result = run_tag_scan_exact_validation(
            mapping,
            platform="launch",
            audit_session_id="audit-123",
        )
        assert result.validation_status == "no_issues"
        assert result.exact_validation_run is True

    def test_apply_validation_to_coverage_summary(self):
        mapping = _mapping(_mapping_item())
        validation = validate_tag_scan_mapping(mapping)
        summary = apply_validation_to_coverage_summary(
            {"scan_type": "tag_scan", "exact_validation_run": False},
            validation,
        )
        assert summary["exact_validation_run"] is True
        assert summary["exact_validation_pass"] is True

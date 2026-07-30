from __future__ import annotations

from core.audit.aggregation.audit_aggregator import (
    aggregate_runtime_audit_result,
    build_audit_coverage_summary,
)


def test_build_audit_coverage_summary_marks_partial_when_inventory_exceeds_terminal():
    summary = build_audit_coverage_summary(
        scan_type="deep_scan",
        requested_urls=["https://example.com/"],
        successful_urls=["https://example.com/"],
        discovered_interactions=[
            {"discovery_id": "a", "interaction_filter_key": "button_click"},
            {"discovery_id": "b", "interaction_filter_key": "text_link"},
        ],
        scenario_results=[
            {"interaction_filter_key": "button_click", "status": "PASS"},
        ],
    )
    assert summary["urls_declared"] == 1
    assert summary["interactions_discovered"] == 2
    assert summary["interactions_terminal"] == 1
    assert summary["completeness_status"] == "partial"
    assert summary["completeness_status"] != "complete"
    assert summary["mandatory_work_non_terminal"] is True
    assert summary["aggregation_accepted"] is False
    assert summary["aggregation_reject_reason"] == "mandatory_work_non_terminal"


def test_build_audit_coverage_summary_complete_when_terminal_matches_inventory():
    summary = build_audit_coverage_summary(
        scan_type="page_scan",
        requested_urls=["https://example.com/"],
        successful_urls=["https://example.com/"],
        discovered_interactions=[
            {"discovery_id": "a", "interaction_filter_key": "button_click"},
        ],
        scenario_results=[
            {"interaction_filter_key": "button_click", "status": "PASS"},
            {"interaction_filter_key": "page_load", "status": "PASS"},
        ],
    )
    assert summary["completeness_status"] == "complete"
    assert summary["mandatory_work_non_terminal"] is False
    assert summary["aggregation_accepted"] is True
    assert summary["validation_status"] == "not_run"


def test_aggregate_runtime_audit_result_rejects_when_mandatory_non_terminal():
    audit_data = {
        "scenario_results": [
            {"interaction_filter_key": "button_click", "status": "PASS"},
        ],
        "discovered_interactions": [
            {"discovery_id": "a", "interaction_filter_key": "button_click"},
            {"discovery_id": "b", "interaction_filter_key": "text_link"},
        ],
        "technical_details": {
            "requested_urls": ["https://example.com/"],
            "successful_urls": ["https://example.com/"],
        },
    }
    out = aggregate_runtime_audit_result(audit_data, scan_type="deep_scan")
    assert out["technical_details"]["aggregation_rejected"] is True
    assert out["evidence_summary"]["completeness_status"] == "partial"
    assert out["evidence_summary"]["completeness_status"] != "complete"


def test_aggregate_runtime_audit_result_stamps_evidence_and_validation():
    audit_data = {
        "scenario_results": [
            {"interaction_filter_key": "button_click", "status": "INFO"},
        ],
        "discovered_interactions": [
            {"discovery_id": "a", "interaction_filter_key": "button_click"},
        ],
        "technical_details": {
            "requested_urls": ["https://example.com/"],
            "successful_urls": ["https://example.com/"],
        },
    }
    out = aggregate_runtime_audit_result(
        audit_data,
        scan_type="deep_scan",
        validation_status="not_run",
        exact_validation_run=False,
    )
    assert out["technical_details"]["coverage_summary"]["scan_type"] == "deep_scan"
    assert out["technical_details"]["validation_summary"]["status"] == "not_run"
    assert out["evidence_summary"]["coverage_summary"]["interactions_terminal"] == 1
    assert out["evidence_summary"]["validation_status"] == "not_run"


def test_aggregate_runtime_audit_result_dedupes_scenarios_and_counts_journeys():
    audit_data = {
        "scenario_results": [
            {
                "scenario_id": "dup-1",
                "page_url": "https://example.com/",
                "interaction_filter_key": "button_click",
                "status": "PASS",
                "title": "CTA",
            },
            {
                "scenario_id": "dup-1",
                "page_url": "https://example.com/",
                "interaction_filter_key": "button_click",
                "status": "PASS",
                "title": "CTA",
            },
        ],
        "journey_results": [{"status": "completed"}, {"status": "failed"}],
        "discovered_interactions": [
            {"discovery_id": "a", "interaction_filter_key": "button_click"},
        ],
        "technical_details": {
            "requested_urls": ["https://example.com/"],
            "successful_urls": ["https://example.com/"],
        },
    }
    out = aggregate_runtime_audit_result(
        audit_data,
        scan_type="deep_scan",
        validation_status="passed",
        exact_validation_run=True,
        validation_summary={"issues_count": 0},
    )
    coverage = out["technical_details"]["coverage_summary"]
    assert coverage["interactions_terminal"] == 1
    assert coverage["journeys_total"] == 2
    assert coverage["journeys_terminal"] == 2
    assert out["technical_details"]["validation_summary"]["issues_count"] == 0

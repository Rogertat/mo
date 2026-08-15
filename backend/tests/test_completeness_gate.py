from __future__ import annotations

from core.audit.coverage.completeness_gate import (
    evaluate_deep_scan_gate,
    evaluate_page_scan_gate,
)


def test_deep_scan_gate_partial_over_five_percent_boundary():
    result = evaluate_deep_scan_gate(
        {
            "urls_checked": 94,
            "urls_failed": 6,
            "interactions_discovered": 10,
            "interactions_terminal": 10,
            "validation_status": "passed",
            "exact_validation_run": True,
            "mandatory_work_non_terminal": False,
            "frontier_empty": True,
        }
    )
    assert result["status"] == "partial"
    assert result["reason_code"] == "page_failure_threshold"


def test_deep_scan_gate_partial_when_validation_not_run():
    result = evaluate_deep_scan_gate(
        {
            "urls_checked": 10,
            "urls_failed": 0,
            "interactions_discovered": 4,
            "interactions_terminal": 4,
            "validation_status": "not_run",
            "exact_validation_run": False,
            "mandatory_work_non_terminal": False,
            "frontier_empty": True,
        }
    )
    assert result["status"] == "partial"
    assert result["reason_code"] == "validation_not_run"


def test_page_scan_gate_complete_when_urls_and_validation_done():
    result = evaluate_page_scan_gate(
        {
            "urls_declared": 2,
            "urls_failed": 0,
            "interactions_eligible": 3,
            "interactions_attempted": 3,
            "validation_status": "passed",
            "exact_validation_run": True,
        }
    )
    assert result["status"] == "complete"


def test_page_scan_gate_complete_with_contract_validation_status():
    result = evaluate_page_scan_gate(
        {
            "urls_declared": 2,
            "urls_failed": 0,
            "interactions_eligible": 3,
            "interactions_attempted": 3,
            "validation_status": "no_issues",
            "exact_validation_run": True,
        }
    )
    assert result["status"] == "complete"


def test_deep_scan_gate_complete_when_issues_found_but_validation_ran():
    result = evaluate_deep_scan_gate(
        {
            "urls_checked": 10,
            "urls_failed": 0,
            "interactions_discovered": 4,
            "interactions_terminal": 4,
            "validation_status": "issues_found",
            "exact_validation_run": True,
            "mandatory_work_non_terminal": False,
            "frontier_empty": True,
        }
    )
    assert result["status"] == "complete"


def test_deep_scan_gate_partial_when_inventory_truncated():
    result = evaluate_deep_scan_gate(
        {
            "urls_checked": 200,
            "urls_failed": 0,
            "interactions_discovered": 4,
            "interactions_terminal": 4,
            "validation_status": "issues_found",
            "exact_validation_run": True,
            "mandatory_work_non_terminal": False,
            "frontier_empty": False,
            "inventory_truncated": True,
            "discovery_max_pages": 200,
        }
    )
    assert result["status"] == "partial"
    assert result["reason_code"] == "inventory_truncated"
    assert "whole site" in result["user_message"].lower()


def test_deep_scan_gate_partial_when_deadline_exceeded_with_page_fails():
    """Truncated discovery + page fails must stay PARTIAL, not FAILED."""
    result = evaluate_deep_scan_gate(
        {
            "urls_checked": 650,
            "urls_failed": 56,
            "interactions_discovered": 10,
            "interactions_terminal": 10,
            "validation_status": "issues_found",
            "exact_validation_run": True,
            "mandatory_work_non_terminal": False,
            "frontier_empty": False,
            "deadline_exceeded": True,
            "inventory_truncated": True,
            "urls_discovered": 706,
        }
    )
    assert result["status"] == "partial"
    assert result["reason_code"] == "discovery_deadline_exceeded"


def test_page_scan_gate_fails_when_more_than_half_urls_fail():
    result = evaluate_page_scan_gate(
        {
            "urls_declared": 4,
            "urls_failed": 3,
            "interactions_eligible": 0,
            "interactions_attempted": 0,
            "validation_status": "passed",
            "exact_validation_run": False,
        }
    )
    assert result["status"] == "failed"

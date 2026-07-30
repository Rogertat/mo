"""Pure completeness gate functions (Phase 1 / E1-S4)."""

from __future__ import annotations

from typing import Any, Dict, Mapping

COMPLETE = "complete"
PARTIAL = "partial"
FAILED = "failed"


def evaluate_deep_scan_gate(summary: Mapping[str, Any]) -> Dict[str, Any]:
    eligible_urls = int(summary.get("urls_checked", 0)) + int(summary.get("urls_failed", 0))
    failed_urls = int(summary.get("urls_failed", 0))
    discovered = int(summary.get("interactions_discovered", 0))
    terminal = int(summary.get("interactions_terminal", 0))
    validation_status = str(summary.get("validation_status", "not_run"))
    exact_validation_run = bool(summary.get("exact_validation_run", False))
    mandatory_non_terminal = bool(summary.get("mandatory_work_non_terminal", False))
    frontier_empty = bool(summary.get("frontier_empty", True))

    if not frontier_empty or mandatory_non_terminal:
        return {
            "status": FAILED,
            "reason_code": "incomplete_ledger",
            "user_message": "Deep Scan did not finish all required work.",
            "technical_details": {"frontier_empty": frontier_empty},
        }
    if validation_status == "failed":
        return {
            "status": FAILED,
            "reason_code": "validation_failed_global",
            "user_message": "Validation failed globally.",
            "technical_details": {"validation_status": validation_status},
        }
    if eligible_urls > 0 and failed_urls / max(eligible_urls, 1) > 0.05:
        return {
            "status": FAILED,
            "reason_code": "page_failure_threshold",
            "user_message": "More than 5% of mandatory pages were unaudited.",
            "technical_details": {"eligible_urls": eligible_urls, "failed_urls": failed_urls},
        }
    if discovered > 0 and terminal < discovered:
        return {
            "status": PARTIAL,
            "reason_code": "interaction_terminal_gap",
            "user_message": "Some discovered interactions did not reach a terminal result.",
            "technical_details": {"discovered": discovered, "terminal": terminal},
        }
    if eligible_urls > 0 and failed_urls > 0:
        return {
            "status": PARTIAL,
            "reason_code": "page_failures_reported",
            "user_message": "Some pages failed but remained within the allowed threshold.",
            "technical_details": {"eligible_urls": eligible_urls, "failed_urls": failed_urls},
        }
    if not exact_validation_run:
        return {
            "status": PARTIAL,
            "reason_code": "validation_not_run",
            "user_message": "Evidence collection completed but validation has not run yet.",
            "technical_details": {"validation_status": validation_status},
        }
    return {
        "status": COMPLETE,
        "reason_code": "complete",
        "user_message": "Deep Scan completed the declared scope.",
        "technical_details": {},
    }


def evaluate_page_scan_gate(summary: Mapping[str, Any]) -> Dict[str, Any]:
    declared = int(summary.get("urls_declared", 0))
    failed_urls = int(summary.get("urls_failed", 0))
    eligible = int(summary.get("interactions_eligible", 0))
    attempted = int(summary.get("interactions_attempted", 0))
    validation_status = str(summary.get("validation_status", "not_run"))
    exact_validation_run = bool(summary.get("exact_validation_run", False))

    if declared > 0 and failed_urls * 2 > declared:
        return {
            "status": FAILED,
            "reason_code": "too_many_failed_urls",
            "user_message": "More than half the requested URLs failed.",
            "technical_details": {"urls_declared": declared, "urls_failed": failed_urls},
        }
    if validation_status == "failed":
        return {
            "status": FAILED,
            "reason_code": "validation_failed_global",
            "user_message": "Validation failed globally.",
            "technical_details": {"validation_status": validation_status},
        }
    if eligible > attempted or failed_urls > 0:
        return {
            "status": PARTIAL,
            "reason_code": "interaction_or_url_failure",
            "user_message": "At least one URL or eligible interaction failed after retry.",
            "technical_details": {"eligible": eligible, "attempted": attempted},
        }
    if not exact_validation_run:
        return {
            "status": PARTIAL,
            "reason_code": "validation_not_run",
            "user_message": "Page Scan finished collection but validation has not run yet.",
            "technical_details": {"validation_status": validation_status},
        }
    return {
        "status": COMPLETE,
        "reason_code": "complete",
        "user_message": "Page Scan completed the declared scope.",
        "technical_details": {},
    }

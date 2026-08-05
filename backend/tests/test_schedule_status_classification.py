"""Tests for schedule FAIL classification: issues found vs engine crash."""

from __future__ import annotations

from types import SimpleNamespace

from controllers.base_controller import (
    _audit_looks_like_engine_crash,
    _normalize_schedule_audit_status,
    _schedule_status_detail,
)


def test_fail_with_scenarios_is_issues_found():
    audit = SimpleNamespace(
        overall_status="FAIL",
        total_scenarios=119,
        failed_scenarios=83,
        recommendations=["Scheduled audit in progress..."],
        technical_details={
            "page_scan_finished": True,
            "page_scan_outcomes": [
                {
                    "ok": True,
                    "url": "https://xerabank.xerago.com/",
                    "scenario_count": 119,
                }
            ],
            "validation_summary": {
                "status": "issues_found",
                "reason": "validation_issues_found",
            },
        },
    )
    assert _audit_looks_like_engine_crash(audit) is False
    assert _normalize_schedule_audit_status("FAIL", audit) == "issues_found"
    detail = _schedule_status_detail("issues_found", audit)
    assert detail is not None
    assert "findings" in detail.lower()


def test_fail_with_zero_scenarios_is_engine_error():
    audit = SimpleNamespace(
        overall_status="FAIL",
        total_scenarios=0,
        failed_scenarios=0,
        recommendations=["Audit in progress..."],
        technical_details={
            "page_scan_finished": True,
            "page_scan_outcomes": [],
            "validation_summary": {
                "status": "not_run",
                "reason": "no_runtime_evidence",
            },
        },
    )
    assert _audit_looks_like_engine_crash(audit) is True
    assert _normalize_schedule_audit_status("FAIL", audit) == "error"
    detail = _schedule_status_detail("error", audit)
    assert detail is not None
    assert "crash" in detail.lower() or "engine" in detail.lower()


def test_background_failure_is_engine_error():
    audit = SimpleNamespace(
        overall_status="FAILED",
        total_scenarios=0,
        failed_scenarios=0,
        recommendations=["Audit failed: boom"],
        technical_details={
            "background_failure": {
                "stage": "run_audit_background",
                "message": "boom",
            }
        },
    )
    assert _audit_looks_like_engine_crash(audit) is True
    assert _normalize_schedule_audit_status("FAILED", audit) == "error"
    detail = _schedule_status_detail("error", audit)
    assert detail is not None
    assert "boom" in detail


def test_completed_status_unchanged():
    assert _normalize_schedule_audit_status("COMPLETED") == "completed"
    assert _normalize_schedule_audit_status("RUNNING") == "running"

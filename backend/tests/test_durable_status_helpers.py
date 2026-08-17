"""Tests for durable Deep Scan status / progress helpers (#6 / #7)."""

from __future__ import annotations

from types import SimpleNamespace

from core.audit.deep_scan.durable_status import (
    apply_ledger_to_realtime_status,
    apply_progress_event_to_evidence,
    format_durable_scan_activity,
    ledger_counts_from_snapshot,
)


def test_format_durable_scan_activity():
    label = format_durable_scan_activity(
        completed=2,
        page_count=50,
        queued=3,
        leased=2,
        max_inflight=5,
    )
    assert "2/50" in label
    assert "inflight cap 5" in label
    assert "3 queued" in label


def test_ledger_counts_from_snapshot_object_and_dict():
    snap = SimpleNamespace(
        page_count=4,
        queued_count=1,
        leased_count=1,
        completed_count=2,
        failed_count=0,
        deferred_count=0,
    )
    assert ledger_counts_from_snapshot(snap)["completed"] == 2
    assert ledger_counts_from_snapshot(
        {
            "page_count": 3,
            "queued": 1,
            "leased": 0,
            "completed": 1,
            "failed": 1,
            "deferred": 0,
        }
    ) == {
        "page_count": 3,
        "queued": 1,
        "leased": 0,
        "completed": 1,
        "failed": 1,
        "deferred": 0,
    }


def test_apply_ledger_to_realtime_status():
    status = {"status": "RUNNING"}
    counts = apply_ledger_to_realtime_status(
        status,
        {
            "page_count": 10,
            "queued": 4,
            "leased": 2,
            "completed": 4,
            "failed": 0,
        },
        max_inflight=5,
    )
    assert counts["page_count"] == 10
    assert status["total_urls"] == 10
    assert status["completed_urls"] == 4
    assert status["pages_queued"] == 4
    assert status["max_inflight_pages"] == 5
    assert "4/10" in status["current_activity"]
    assert status["progress_percentage"] == 40


def test_apply_ledger_includes_current_page_interactions():
    status = {
        "status": "RUNNING",
        "current_page_total_interactions": 20,
        "current_page_completed_interactions": 5,
    }
    apply_ledger_to_realtime_status(
        status,
        {
            "page_count": 10,
            "queued": 4,
            "leased": 2,
            "completed": 1,
            "failed": 0,
        },
        max_inflight=5,
    )
    assert status["progress_percentage"] == 12


def test_apply_progress_event_to_evidence():
    evidence = apply_progress_event_to_evidence(
        {},
        {
            "state": "SCANNING_PAGES",
            "page_ledger": {
                "page_count": 8,
                "queued": 2,
                "leased": 1,
                "completed": 5,
                "failed": 0,
            },
        },
        max_inflight=5,
    )
    assert evidence["total_urls"] == 8
    assert evidence["completed_urls"] == 5
    assert evidence["pages_queued"] == 2
    assert "5/8" in evidence["current_activity"]


def test_build_deep_scan_outcome_report_xerago_like_partial():
    from core.audit.deep_scan.durable_status import (
        apply_deep_scan_outcome_report,
        build_deep_scan_outcome_report,
        resolve_durable_finish_outcome,
    )

    snap = {
        "page_count": 706,
        "queued": 0,
        "leased": 0,
        "completed": 640,
        "failed": 66,
        "deferred": 0,
        "pages": [
            {"status": "failed", "reason": "page_budget_exceeded_terminal"},
            {"status": "failed", "reason": "page_budget_exceeded_terminal"},
            {"status": "failed", "reason": "navigation_error"},
            {"status": "completed", "reason": ""},
        ],
    }
    report = build_deep_scan_outcome_report(
        ledger_snap=snap,
        discovery_meta={
            "urls_discovered": 706,
            "deadline_exceeded": True,
            "inventory_truncated": True,
            "discovery_status": "partial",
        },
        completeness_status="partial",
    )
    assert report["urls_discovered"] == 706
    assert report["deadline_exceeded"] is True
    assert report["pages_completed"] == 640
    assert report["pages_failed"] == 66
    assert report["pages_timed_out"] == 2
    assert report["completeness_status"] == "partial"
    assert resolve_durable_finish_outcome(
        completeness_status="partial",
        outcome_report=report,
    ) == "PARTIAL"

    evidence, technical = apply_deep_scan_outcome_report({}, {}, report)
    assert evidence["deep_scan_outcome"]["pages_timed_out"] == 2
    assert technical["discovery_status"] == "partial"
    assert "PARTIAL" in evidence["deep_scan_disclaimer"]


def test_resolve_durable_finish_outcome_prefers_partial_over_complete_when_gaps():
    from core.audit.deep_scan.durable_status import resolve_durable_finish_outcome

    assert (
        resolve_durable_finish_outcome(
            completeness_status="complete",
            outcome_report={"pages_failed": 3},
        )
        == "PARTIAL"
    )
    assert (
        resolve_durable_finish_outcome(
            completeness_status="failed",
            outcome_report={"pages_failed": 3},
        )
        == "FAILED"
    )
    assert (
        resolve_durable_finish_outcome(
            completeness_status="complete",
            outcome_report={},
        )
        == "COMPLETED"
    )

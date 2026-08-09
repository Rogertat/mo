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

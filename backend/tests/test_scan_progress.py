"""Live scan progress: pages completed plus current-page interactions."""

from __future__ import annotations

from core.audit.coverage.progress import (
    ScanProgressTracker,
    build_scan_progress_fields,
    calculate_scan_progress_percentage,
    overlay_progress_on_status,
)


def test_page_progress_examples():
    assert calculate_scan_progress_percentage(total_pages=10, completed_pages=0) == 0
    assert calculate_scan_progress_percentage(total_pages=10, completed_pages=2) == 20
    assert calculate_scan_progress_percentage(total_pages=10, completed_pages=5) == 50
    assert calculate_scan_progress_percentage(total_pages=10, completed_pages=10) == 99


def test_current_page_interaction_fraction():
    # Page 1 of 10 done; page 2 is 5/20 interactions → 12%
    percent = calculate_scan_progress_percentage(
        total_pages=10,
        completed_pages=1,
        current_page_total_interactions=20,
        current_page_completed_interactions=5,
    )
    assert percent == 12


def test_single_page_scan_follows_interactions():
    assert (
        calculate_scan_progress_percentage(
            total_pages=1,
            completed_pages=0,
            current_page_total_interactions=20,
            current_page_completed_interactions=0,
        )
        == 0
    )
    assert (
        calculate_scan_progress_percentage(
            total_pages=1,
            completed_pages=0,
            current_page_total_interactions=20,
            current_page_completed_interactions=5,
        )
        == 25
    )
    assert (
        calculate_scan_progress_percentage(
            total_pages=1,
            completed_pages=0,
            current_page_total_interactions=20,
            current_page_completed_interactions=20,
        )
        == 99
    )


def test_build_scan_progress_fields_shape():
    fields = build_scan_progress_fields(
        total_pages=10,
        completed_pages=1,
        current_page=2,
        current_page_total_interactions=20,
        current_page_completed_interactions=5,
        total_scenarios=5,
        passed_scenarios=4,
        failed_scenarios=1,
    )
    assert fields["progress_percentage"] == 12
    assert fields["total_urls"] == 10
    assert fields["completed_urls"] == 1
    assert fields["pages_completed"] == 1
    assert fields["current_url_index"] == 2
    assert fields["current_page_total_interactions"] == 20
    assert fields["current_page_completed_interactions"] == 5
    assert fields["total_scenarios"] == 5
    assert "interactions" in str(fields["current_activity"]).lower()


def test_overlay_progress_on_status_from_evidence():
    status = {"status": "RUNNING"}
    overlay_progress_on_status(
        status,
        {
            "total_urls": 10,
            "completed_urls": 1,
            "current_page_total_interactions": 20,
            "current_page_completed_interactions": 5,
            "total_scenarios": 5,
            "passed_scenarios": 4,
            "failed_scenarios": 1,
        },
    )
    assert status["progress_percentage"] == 12
    assert status["pages_completed"] == 1
    assert status["current_page_completed_interactions"] == 5
    assert status["total_scenarios"] == 5


def test_overlay_does_not_change_completed_status():
    status = {"status": "COMPLETED", "progress_percentage": 100}
    overlay_progress_on_status(
        status,
        {"total_urls": 10, "completed_urls": 2},
    )
    assert status["progress_percentage"] == 100


def test_tracker_aggregates_inflight_pages(monkeypatch):
    stamped = []

    def _fake_stamp(**kwargs):
        stamped.append(kwargs)
        return True

    monkeypatch.setattr(
        "core.audit.coverage.stamp.stamp_live_progress_counters",
        _fake_stamp,
    )
    tracker = ScanProgressTracker(
        audit_id=1,
        audit_session_id="audit_x",
        total_pages=10,
        min_flush_interval_s=0.0,
    )
    tracker.update_page_interactions(
        "https://example.com/a",
        page_index=2,
        total_interactions=20,
        completed_interactions=5,
    )
    tracker.completed_pages = 1
    fields = tracker.snapshot_fields()
    assert fields["progress_percentage"] == 12
    assert fields["current_page_total_interactions"] == 20
    tracker.complete_page("https://example.com/a", scenario_count=20, passed_count=18)
    assert tracker.completed_pages == 2
    assert stamped
    assert stamped[-1]["completed_urls"] == 2

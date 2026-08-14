"""Unit tests for /status overall_status → realtime mapping (cancel terminal)."""

from __future__ import annotations

from controllers.base_controller import apply_realtime_overall_status


def test_cancelled_is_terminal_not_running():
    payload: dict = {"status": "RUNNING", "progress_percentage": 40}
    assert apply_realtime_overall_status(payload, "CANCELLED") == "CANCELLED"
    assert payload["status"] == "CANCELLED"
    assert payload["progress_percentage"] == 100
    assert payload["current_activity"] == "Audit cancelled"


def test_canceled_spelling_is_terminal():
    payload: dict = {}
    assert apply_realtime_overall_status(payload, "canceled") == "CANCELLED"
    assert payload["status"] == "CANCELLED"


def test_business_result_maps_to_completed():
    payload: dict = {}
    assert apply_realtime_overall_status(payload, "PASS") == "COMPLETED"
    assert payload["status"] == "COMPLETED"
    assert payload["progress_percentage"] == 100


def test_running_stays_running():
    payload: dict = {"progress_percentage": 12}
    assert apply_realtime_overall_status(payload, "RUNNING") == "RUNNING"
    assert payload["status"] == "RUNNING"
    assert payload["progress_percentage"] == 12

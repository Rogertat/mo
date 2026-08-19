"""Progress stamps from /api/run_audit celery consumer for the Progress page."""

from __future__ import annotations

from unittest.mock import patch

import pytest


@pytest.mark.unit
def test_stamp_run_audit_page_progress_writes_status_counters():
    from core.celery_audit_consumer import _stamp_run_audit_page_progress

    with patch(
        "core.celery_audit_consumer.stamp_live_progress_counters",
        return_value=True,
    ) as stamp:
        _stamp_run_audit_page_progress(
            audit_id=42,
            audit_session_id="audit_session_test",
            total_urls=3,
            completed_urls=1,
            discovered_urls=["https://example.com/a"],
        )

    stamp.assert_called_once()
    kwargs = stamp.call_args.kwargs
    assert kwargs["audit_id"] == 42
    assert kwargs["audit_session_id"] == "audit_session_test"
    assert kwargs["total_urls"] == 3
    assert kwargs["completed_urls"] == 1
    assert kwargs["current_activity"] == "Checking pages 1/3"
    assert kwargs["discovered_urls"] == ["https://example.com/a"]
    assert kwargs["discovery_source"] == "celery_audit_consumer"


@pytest.mark.unit
def test_stamp_run_audit_page_progress_forwards_interaction_counters():
    from core.celery_audit_consumer import _stamp_run_audit_page_progress

    with patch(
        "core.celery_audit_consumer.stamp_live_progress_counters",
        return_value=True,
    ) as stamp:
        _stamp_run_audit_page_progress(
            audit_id=42,
            audit_session_id="audit_session_test",
            total_urls=5,
            completed_urls=0,
            current_url_index=1,
            current_page_total_interactions=67,
            current_page_completed_interactions=10,
        )

    kwargs = stamp.call_args.kwargs
    assert kwargs["current_url_index"] == 1
    assert kwargs["current_page_total_interactions"] == 67
    assert kwargs["current_page_completed_interactions"] == 10


@pytest.mark.unit
def test_stamp_run_audit_page_progress_skips_without_ids():
    from core.celery_audit_consumer import _stamp_run_audit_page_progress

    with patch(
        "core.celery_audit_consumer.stamp_live_progress_counters"
    ) as stamp:
        _stamp_run_audit_page_progress(
            audit_id=None,
            audit_session_id=None,
            total_urls=1,
            completed_urls=0,
        )

    stamp.assert_not_called()


@pytest.mark.unit
def test_stamp_run_audit_page_progress_does_not_raise():
    from core.celery_audit_consumer import _stamp_run_audit_page_progress

    with patch(
        "core.celery_audit_consumer.stamp_live_progress_counters",
        side_effect=RuntimeError("db down"),
    ):
        _stamp_run_audit_page_progress(
            audit_id=7,
            audit_session_id="audit_x",
            total_urls=1,
            completed_urls=1,
        )

"""Tests for Launch CTA shared-page path helpers."""

from services.cta_tracking_engine import (
    WorkerResult,
    _aggregate_launch_cta_worker_results,
    _build_launch_cta_analysis_response,
    _normalize_audit_url_key,
)


def test_normalize_audit_url_key_strips_www_and_trailing_slash():
    assert _normalize_audit_url_key("https://www.example.com/path/") == "example.com/path"


def test_aggregate_launch_cta_worker_results():
    results = _aggregate_launch_cta_worker_results([
        WorkerResult(
            worker_id=1,
            iteration=0,
            success=True,
            button_info="btn",
            tracking_calls=1,
            has_link_tracking=True,
            link_type="lnk_o",
            error=None,
            navigation_occurred=False,
            popup_detected=False,
            timeout_occurred=False,
        ),
        WorkerResult(
            worker_id=1,
            iteration=1,
            success=False,
            button_info="btn2",
            tracking_calls=0,
            has_link_tracking=False,
            link_type=None,
            error="timeout",
            navigation_occurred=True,
            popup_detected=False,
            timeout_occurred=True,
        ),
    ])

    assert results.total_iterations == 2
    assert results.successful_interactions == 1
    assert results.failed_interactions == 1
    assert results.total_tracking_calls == 1
    assert results.tracking_calls_with_link_params == 1
    assert results.navigation_events == 1
    assert results.timeout_events == 1


def test_build_launch_cta_analysis_response_zero_iterations():
    payload = _build_launch_cta_analysis_response(
        _aggregate_launch_cta_worker_results([]),
    )
    assert payload["total_interactions"] == 0
    assert payload["cta_scenarios"][0]["status"] == "FAIL"
    assert payload["cta_scenarios"][0]["scenario_id"] == "button_tracking_summary"

"""The progress bar must reflect step STATES — 100% only when everything is done.

Regression (2026-07-09): current_step counts a running step as finished, so the bar hit
100% the moment the final "Build & Publish in Adobe" step STARTED (still ~30s of Adobe
build to go; before the sub-step split it read 100% for the whole ~3-minute publish).
"""

from core.governance.implementation_progress import implementation_progress_percent


def _steps(*statuses: str):
    return [{"id": f"s{i}", "status": status} for i, status in enumerate(statuses)]


def test_last_step_running_is_not_100_percent():
    # 8 of 9 done, final step running -> ~94%, NOT 100%.
    steps = _steps(*(["completed"] * 8), "running")
    progress = implementation_progress_percent(steps, status="running")
    assert 90 <= progress < 100


def test_all_completed_and_run_completed_is_100():
    steps = _steps(*(["completed"] * 9))
    assert implementation_progress_percent(steps, status="completed") == 100


def test_all_steps_completed_but_run_not_finalized_caps_at_99():
    # Between the last step completing and the finalize block persisting heal history.
    steps = _steps(*(["completed"] * 9))
    assert implementation_progress_percent(steps, status="running") == 99


def test_running_step_earns_half_credit():
    steps = _steps("completed", "running", "pending", "pending")
    assert implementation_progress_percent(steps, status="running") == (1.5 / 4) * 100


def test_error_step_earns_no_credit():
    steps = _steps("completed", "error", "pending")
    progress = implementation_progress_percent(steps, status="error")
    assert progress == (1 / 3) * 100


def test_legacy_record_without_steps_falls_back_to_current_step():
    assert implementation_progress_percent([], status="running", current_step=2, total_steps=4) == 50
    # Legacy fallback still cannot read 100 while running.
    assert implementation_progress_percent([], status="running", current_step=4, total_steps=4) == 99
    assert implementation_progress_percent(None, status="completed", current_step=4, total_steps=4) == 100


def test_empty_everything_is_zero():
    assert implementation_progress_percent([], status="pending") == 0

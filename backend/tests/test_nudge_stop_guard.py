"""Fix (2026-07-03): the AEP nudge phase must stop early on hostile pages."""

from services.aep_websdk_audit_engine import (
    NUDGE_MAX_ATTEMPTS,
    NUDGE_MAX_CONSECUTIVE_FAILS,
    NUDGE_TIME_BUDGET_S,
    _nudge_stop_reason,
)


def test_keeps_going_when_all_limits_ok():
    assert _nudge_stop_reason(
        clicks_done=1, attempted=2, consecutive_fails=1, elapsed_s=3.0
    ) is None


def test_stops_at_ten_successful_clicks():
    r = _nudge_stop_reason(clicks_done=10, attempted=10, consecutive_fails=0, elapsed_s=1.0)
    assert r and "10 successful" in r


def test_stops_at_attempt_cap():
    r = _nudge_stop_reason(
        clicks_done=0, attempted=NUDGE_MAX_ATTEMPTS, consecutive_fails=3, elapsed_s=5.0
    )
    assert r and "attempt cap" in r


def test_stops_at_time_budget():
    r = _nudge_stop_reason(
        clicks_done=0, attempted=2, consecutive_fails=1, elapsed_s=NUDGE_TIME_BUDGET_S + 0.1
    )
    assert r and "time budget" in r


def test_stops_after_consecutive_failures():
    r = _nudge_stop_reason(
        clicks_done=0, attempted=NUDGE_MAX_CONSECUTIVE_FAILS,
        consecutive_fails=NUDGE_MAX_CONSECUTIVE_FAILS, elapsed_s=12.0
    )
    assert r and "in a row" in r
    assert "blocks automated interaction" in r


def test_mlb_scenario_stops_well_before_604_candidates():
    # Simulate the mlb.com case: every click fails at ~2.3s. The consecutive-fail
    # guard must trigger long before we grind through hundreds of candidates.
    consecutive = 0
    attempted = 0
    elapsed = 0.0
    stopped_at = None
    for i in range(604):
        reason = _nudge_stop_reason(
            clicks_done=0, attempted=attempted, consecutive_fails=consecutive, elapsed_s=elapsed
        )
        if reason:
            stopped_at = i
            break
        attempted += 1
        consecutive += 1  # all fail
        elapsed += 2.3
    assert stopped_at is not None
    assert stopped_at <= NUDGE_MAX_CONSECUTIVE_FAILS  # ~5 tries, not 604

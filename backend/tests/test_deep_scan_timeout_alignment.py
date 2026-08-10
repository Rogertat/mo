"""Phase 5: discovery / stuck / defer timeout alignment."""

from __future__ import annotations


def test_discovering_stuck_defaults_to_budget_plus_180(monkeypatch):
    monkeypatch.delenv("AUDIT_DISCOVERING_STUCK_SECONDS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    from core.jobs.audit_task_config import discovering_stuck_threshold_seconds

    assert discovering_stuck_threshold_seconds() == 1080


def test_discovering_stuck_scales_with_raised_budget(monkeypatch):
    monkeypatch.delenv("AUDIT_DISCOVERING_STUCK_SECONDS", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", "1200")
    from core.jobs.audit_task_config import discovering_stuck_threshold_seconds

    assert discovering_stuck_threshold_seconds() == 1380


def test_durable_stuck_floor_and_clamp_to_discovering(monkeypatch):
    monkeypatch.delenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", raising=False)
    monkeypatch.delenv("AUDIT_DISCOVERING_STUCK_SECONDS", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    from core.jobs.audit_task_config import durable_stuck_threshold_seconds

    assert durable_stuck_threshold_seconds() == 1800

    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "2000")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "100")
    assert durable_stuck_threshold_seconds() == 2000


def test_schedule_stuck_stays_short_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", raising=False)
    from core.jobs.audit_task_config import (
        aligned_deep_scan_timeouts,
        schedule_stuck_threshold_seconds,
    )

    assert schedule_stuck_threshold_seconds() == 420
    snap = aligned_deep_scan_timeouts()
    assert snap["schedule_stuck_s"] == 420
    assert snap["discovery_budget_s"] == 900
    assert snap["discovering_stuck_s"] >= snap["discovery_budget_s"]
    assert snap["durable_stuck_s"] >= snap["discovering_stuck_s"]
    assert snap["aligned"] is True
    assert snap["defer_max_attempts"] == 1


def test_defer_max_attempts_default_and_override(monkeypatch):
    monkeypatch.delenv("AUDIT_DEFER_MAX_ATTEMPTS", raising=False)
    from core.jobs.audit_task_config import defer_max_attempts

    assert defer_max_attempts() == 1
    monkeypatch.setenv("AUDIT_DEFER_MAX_ATTEMPTS", "2")
    assert defer_max_attempts() == 2


def test_stuck_recovery_reexports_aligned_durable_threshold(monkeypatch):
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "1500")
    monkeypatch.setenv("AUDIT_DURABLE_STUCK_AUDIT_SECONDS", "200")
    from core.jobs.audit_stuck_recovery import durable_stuck_threshold_seconds

    assert durable_stuck_threshold_seconds() == 1500

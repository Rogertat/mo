"""Tests for audit workflow performance timing."""

from core.audit.workflow_timing import (
    STAGE_AUDIT,
    STAGE_DIAGNOSIS,
    AuditWorkflowTiming,
    build_stage_metrics,
    format_duration_compact,
)


def test_build_stage_metrics_durations():
    stage = build_stage_metrics(
        stage=STAGE_AUDIT,
        started_at="2026-06-19T10:00:00+00:00",
        ended_at="2026-06-19T10:00:01.500+00:00",
        start_monotonic=100.0,
        end_monotonic=101.5,
    )
    assert stage["duration_ms"] == 1500.0
    assert stage["duration_seconds"] == 1.5
    assert stage["label"] == "Audit"


def test_format_duration_compact():
    assert format_duration_compact(30) == "30s"
    assert format_duration_compact(140) == "2m 20s"
    assert format_duration_compact(3725) == "1h 2m 5s"


def test_audit_workflow_timing_stages_and_total():
    timing = AuditWorkflowTiming(audit_session_id="sess-1", audit_id=99)
    timing.start_workflow()
    timing.start_stage(STAGE_AUDIT)
    timing.end_stage(STAGE_AUDIT)
    timing.start_stage(STAGE_DIAGNOSIS)
    timing.end_stage(STAGE_DIAGNOSIS)

    metrics = timing.finalize_total(includes_auto_heal=False)
    assert metrics["audit"]["stage"] == STAGE_AUDIT
    assert metrics["diagnosis"]["stage"] == STAGE_DIAGNOSIS
    assert metrics["auto_heal"] is None
    assert metrics["total"]["includes_auto_heal"] is False
    assert metrics["total"]["duration_ms"] is not None
    assert metrics["total"]["duration_seconds"] is not None

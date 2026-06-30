"""Tests for structured probe failure logging."""

from services.interaction_probes.probe_common import (
    ProbeDiagnostics,
    build_probe_failure_scenario,
    log_probe_failure,
)


def test_log_probe_failure_builds_message():
    diagnostics = log_probe_failure(
        stage="hover",
        reason="Element detached",
        selector="#nav-a",
        control_label="Products",
        retry_count=2,
        duration_ms=420.5,
    )
    assert diagnostics.stage == "hover"
    assert diagnostics.reason == "Element detached"
    assert diagnostics.selector == "#nav-a"
    assert diagnostics.retry_count == 2


def test_build_probe_failure_scenario_includes_diagnostics():
    diagnostics = ProbeDiagnostics(
        stage="hover",
        reason="timeout",
        selector="#cta",
        control_label="Buy",
        retry_count=1,
        duration_ms=900.0,
    )
    scenario = build_probe_failure_scenario(
        "hover_interaction_tracking",
        "Hover Interaction Tracking",
        diagnostics,
        interaction_kind="hover",
    )
    assert scenario["status"] == "WARN"
    assert scenario["probe_diagnostics"]["stage"] == "hover"
    assert scenario["element_metadata"]["interaction_kind"] == "hover"

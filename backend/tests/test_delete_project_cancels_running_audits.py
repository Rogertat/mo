"""Project delete must cancel in-flight diagnosis before removing audit rows."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from controllers.base_controller import _cancel_running_presence_audits_for_project


def test_cancel_running_presence_audits_signals_orchestrator_and_marks_cancelled():
    running = SimpleNamespace(
        audit_session_id="sess-running-1",
        overall_status="RUNNING",
        recommendations=None,
    )
    completed = SimpleNamespace(
        audit_session_id="sess-done",
        overall_status="PASS",
        recommendations=None,
    )

    db = MagicMock()
    # Only RUNNING rows are selected by the helper; emulate that filter result.
    db.exec.return_value.all.return_value = [running]

    with patch(
        "controllers.base_controller.AuditOrchestrator.cancel_audit"
    ) as cancel_audit:
        cancelled = _cancel_running_presence_audits_for_project(db, 42)

    assert cancelled == 1
    cancel_audit.assert_called_once_with("sess-running-1")
    assert running.overall_status == "CANCELLED"
    assert running.recommendations == [
        "Audit was cancelled because the project was deleted"
    ]
    db.add.assert_called_once_with(running)
    db.flush.assert_called_once()
    assert completed.overall_status == "PASS"


def test_cancel_running_presence_audits_noop_when_none_running():
    db = MagicMock()
    db.exec.return_value.all.return_value = []

    with patch(
        "controllers.base_controller.AuditOrchestrator.cancel_audit"
    ) as cancel_audit:
        cancelled = _cancel_running_presence_audits_for_project(db, 99)

    assert cancelled == 0
    cancel_audit.assert_not_called()
    db.flush.assert_not_called()

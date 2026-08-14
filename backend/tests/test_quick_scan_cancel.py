"""Quick scan cancel: status manager flags + cooperative scanner stop."""

from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import OperationalError

from core.quick_scan.status_manager import QuickScanStatusManager


@pytest.fixture
def manager():
    mgr = QuickScanStatusManager.__new__(QuickScanStatusManager)
    mgr._duration_column = False
    mgr._cancellation_flags = {}
    return mgr


def test_cancel_scan_sets_flag_and_updates_running_row(manager):
    execute = MagicMock()
    execute.return_value.mappings.return_value.first.return_value = {"status": "RUNNING"}
    session = MagicMock()
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    session.execute = execute
    session.commit = MagicMock()
    session.rollback = MagicMock()

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        result = manager.cancel_scan("scan_abc")

    assert result["status"] == "cancelled"
    assert manager._cancellation_flags["scan_abc"] is True
    # SELECT then UPDATE
    assert execute.call_count == 2
    update_params = execute.call_args_list[1][0][1]
    assert update_params["status"] == "CANCELLED"


def test_cancel_scan_falls_back_to_failed_when_check_blocks(manager):
    """When chk_qss_status rejects CANCELLED, persist FAILED with cancel message."""
    select_row = {"status": "RUNNING"}
    execute_result = MagicMock()
    execute_result.mappings.return_value.first.return_value = select_row

    constraint_err = OperationalError(
        "stmt",
        {},
        Exception("(3819, \"Check constraint 'chk_qss_status' is violated.\")"),
    )

    session = MagicMock()
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    session.rollback = MagicMock()
    session.commit = MagicMock()

    call_state = {"n": 0}

    def execute_side_effect(*args, **kwargs):
        call_state["n"] += 1
        if call_state["n"] == 1:
            return execute_result
        params = args[1] if len(args) > 1 else {}
        if isinstance(params, dict) and params.get("status") == "CANCELLED":
            raise constraint_err
        return execute_result

    session.execute = MagicMock(side_effect=execute_side_effect)

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        with patch.object(manager, "_ensure_cancelled_status_allowed"):
            result = manager.cancel_scan("scan_chk")

    assert result["status"] == "cancelled"
    assert manager._cancellation_flags["scan_chk"] is True
    failed_calls = [
        c
        for c in session.execute.call_args_list
        if len(c[0]) > 1
        and isinstance(c[0][1], dict)
        and c[0][1].get("status") == "FAILED"
    ]
    assert failed_calls, "expected FAILED fallback UPDATE"


def test_get_status_maps_failed_cancel_to_cancelled(manager):
    row = {
        "scan_session_id": "scan_1",
        "project_id": 1,
        "url": "https://example.com",
        "status": "FAILED",
        "progress_percentage": 10,
        "current_phase": "cancelled",
        "current_activity": "Scan cancelled by user",
        "start_time": None,
        "completed_time": None,
        "last_update": None,
        "error": "Scan cancelled by user",
        "scan_duration_seconds": None,
    }
    execute = MagicMock()
    execute.return_value.mappings.return_value.first.return_value = row
    session = MagicMock()
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    session.execute = execute

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        with patch.object(manager, "_has_duration_column", return_value=False):
            status = manager.get_status("scan_1")

    assert status["status"] == "CANCELLED"


def test_cancel_scan_already_completed(manager):
    execute = MagicMock()
    execute.return_value.mappings.return_value.first.return_value = {"status": "COMPLETED"}
    session = MagicMock()
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    session.execute = execute

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        result = manager.cancel_scan("scan_done")

    assert result["status"] == "already_completed"
    assert manager.is_scan_cancelled("scan_done") is True


def test_cancel_scan_not_found(manager):
    execute = MagicMock()
    execute.return_value.mappings.return_value.first.return_value = None
    session = MagicMock()
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    session.execute = execute

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        result = manager.cancel_scan("scan_missing")

    assert result["status"] == "not_found"


def test_complete_scan_skipped_when_cancelled(manager):
    manager._cancellation_flags["scan_x"] = True
    with patch.object(manager, "is_scan_cancelled", return_value=True):
        with patch("core.quick_scan.status_manager.Session") as session_cls:
            manager.complete_scan("scan_x", {"success": True})
            session_cls.assert_not_called()


def test_ensure_not_cancelled_raises():
    from core.quick_scan.scanner import QuickScanCancelled, _ensure_not_cancelled

    with patch(
        "core.quick_scan.scanner.scan_status_manager.is_scan_cancelled",
        return_value=True,
    ):
        with pytest.raises(QuickScanCancelled):
            _ensure_not_cancelled("scan_stop")

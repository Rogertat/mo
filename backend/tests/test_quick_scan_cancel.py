"""Quick scan cancel: status manager flags + cooperative scanner stop."""

from unittest.mock import MagicMock, patch

import pytest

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

    with patch("core.quick_scan.status_manager.Session", return_value=session):
        result = manager.cancel_scan("scan_abc")

    assert result["status"] == "cancelled"
    assert manager._cancellation_flags["scan_abc"] is True
    # SELECT then UPDATE
    assert execute.call_count == 2
    update_sql = str(execute.call_args_list[1][0][0])
    assert "CANCELLED" in update_sql or execute.call_args_list[1][0][1]["status"] == "CANCELLED"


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

"""Project delete must purge deploy_requests before autotag_configure."""

from unittest.mock import MagicMock

from controllers.base_controller import _purge_deploy_requests_for_project


def test_purge_deploy_requests_for_project_executes_delete():
    db = MagicMock()
    _purge_deploy_requests_for_project(db, 246)
    assert db.execute.call_count == 2
    first_sql = str(db.execute.call_args_list[0][0][0])
    second_sql = str(db.execute.call_args_list[1][0][0])
    assert "deploy_requests" in first_sql
    assert "autotag_configure" in first_sql
    assert "deploy_requests" in second_sql
    assert db.execute.call_args_list[0][0][1] == {"project_id": 246}
    assert db.execute.call_args_list[1][0][1] == {"project_id": 246}
    db.flush.assert_called_once()

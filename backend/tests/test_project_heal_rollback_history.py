from __future__ import annotations

import json
from unittest.mock import MagicMock

from sqlmodel import Session, SQLModel, create_engine

from controllers.base_controller import _purge_heal_rollback_history_for_project
from core.heal.launch.core.history import append_adobe_heal_history
from core.heal.project_history import (
    count_project_heal_history,
    list_project_heal_history,
    record_project_heal_event,
)
from models.heal_history import ProjectHealRollbackHistoryDB


def _session() -> Session:
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine, tables=[ProjectHealRollbackHistoryDB.__table__])
    return Session(engine)


def test_history_is_isolated_by_project_id():
    session = _session()
    record_project_heal_event(
        project_id=101,
        platform="gtm",
        action="heal",
        status="completed",
        implementation_id="gtm_a",
        session=session,
    )
    record_project_heal_event(
        project_id=202,
        platform="gtm",
        action="heal",
        status="completed",
        implementation_id="gtm_b",
        session=session,
    )

    rows_a = list_project_heal_history(session, 101)
    rows_b = list_project_heal_history(session, 202)

    assert [row.project_id for row in rows_a] == [101]
    assert [row.implementation_id for row in rows_a] == ["gtm_a"]
    assert [row.project_id for row in rows_b] == [202]
    assert [row.implementation_id for row in rows_b] == ["gtm_b"]
    assert count_project_heal_history(session, 101) == 1
    assert count_project_heal_history(session, 202) == 1


def test_heal_and_rollback_are_separate_rows_for_same_project():
    session = _session()
    record_project_heal_event(
        project_id=55,
        platform="adobe_launch",
        action="heal",
        status="completed",
        implementation_id="adobe_1",
        actor_email="healer@example.com",
        session=session,
    )
    record_project_heal_event(
        project_id=55,
        platform="adobe_launch",
        action="rollback",
        status="rolled_back",
        implementation_id="adobe_1",
        actor_email="healer@example.com",
        session=session,
    )

    rows = list_project_heal_history(session, 55)
    actions = [row.action for row in rows]
    assert actions.count("heal") == 1
    assert actions.count("rollback") == 1
    assert all(row.project_id == 55 for row in rows)


def test_list_filters_by_project_id_and_action():
    session = _session()
    record_project_heal_event(
        project_id=7,
        platform="aep_websdk",
        action="heal",
        status="completed",
        session=session,
    )
    record_project_heal_event(
        project_id=7,
        platform="aep_websdk",
        action="rollback",
        status="rolled_back",
        session=session,
    )
    record_project_heal_event(
        project_id=8,
        platform="aep_websdk",
        action="heal",
        status="completed",
        session=session,
    )

    only_heal = list_project_heal_history(session, 7, action="heal")
    assert len(only_heal) == 1
    assert only_heal[0].action == "heal"
    assert only_heal[0].project_id == 7
    assert list_project_heal_history(session, 9) == []


def test_history_is_not_dropped_after_one_day():
    session = _session()
    from datetime import datetime, timedelta, timezone

    old = datetime.now(timezone.utc) - timedelta(days=2)
    record_project_heal_event(
        project_id=44,
        platform="adobe_launch",
        action="heal",
        status="verified",
        implementation_id="adobe_old",
        session=session,
    )
    rows = list_project_heal_history(session, 44)
    assert len(rows) == 1
    rows[0].created_at = old.replace(tzinfo=None)
    session.add(rows[0])
    session.commit()

    listed = list_project_heal_history(session, 44)
    assert len(listed) == 1
    assert listed[0].implementation_id == "adobe_old"
    assert listed[0].project_id == 44


def test_record_project_heal_event_does_not_raise_without_session(monkeypatch):
    def _boom():
        raise RuntimeError("no database session")

    monkeypatch.setattr("database.get_db_session", _boom)
    record_project_heal_event(
        project_id=12,
        platform="gtm",
        action="heal",
        status="completed",
        config=object(),
    )
    record_project_heal_event(
        project_id=0,
        platform="gtm",
        action="heal",
        status="completed",
    )


def test_existing_json_history_still_written(monkeypatch):
    monkeypatch.setattr(
        "database.get_db_session",
        lambda: (_ for _ in ()).throw(RuntimeError("no database session")),
    )

    class _FakeConfig:
        id = 1
        project_id = 10

        def __init__(self):
            self.auto_tag_schema_details = json.dumps({"adobe_heal_history": []})

    config = _FakeConfig()
    append_adobe_heal_history(
        config,
        "adobe_impl_json",
        {
            "heal_context": {"row_keys": ["key1"], "scenario_ids": ["cta_1"]},
            "deploy_status": "completed",
            "created": {"rules": [], "data_elements": []},
        },
        actor_email="healer@example.com",
    )
    schema = json.loads(config.auto_tag_schema_details)
    assert schema["adobe_heal_history"][0]["implementation_id"] == "adobe_impl_json"
    assert schema["adobe_heal_history"][0]["completed_at"]


def test_purge_heal_rollback_history_for_project():
    db = MagicMock()
    _purge_heal_rollback_history_for_project(db, 321)
    sql = str(db.execute.call_args[0][0])
    assert "project_heal_rollback_history" in sql
    assert db.execute.call_args[0][1] == {"project_id": 321}
    db.flush.assert_called_once()

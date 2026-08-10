"""Behavior tests for fast schedule list (SQL page + running-only reconcile)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from controllers.base_controller import (
    _reconcile_schedule_statuses,
    _resolve_schedule_active_flag,
    _schedule_owner_email_filter,
)
from db.query import audit_queries
from models import AnalyticsPresenceAuditDB, AuditScheduleDB, ProjectDB, UserDB


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_resolve_schedule_active_flag():
    assert _resolve_schedule_active_flag(True, "all") is None
    assert _resolve_schedule_active_flag(False, "all") is True
    assert _resolve_schedule_active_flag(True, "active") is True
    assert _resolve_schedule_active_flag(True, "inactive") is False


def test_schedule_owner_email_filter_by_role():
    admin = UserDB(name="A", email="a@x.com", role="admin", hashed_password="x")
    viewer = UserDB(name="V", email="v@x.com", role="viewer", hashed_password="x")
    editor = UserDB(name="E", email="Ed@X.com", role="editor", hashed_password="x")
    assert _schedule_owner_email_filter(admin) is None
    assert _schedule_owner_email_filter(viewer) is None
    assert _schedule_owner_email_filter(editor) == "ed@x.com"


def test_count_and_page_with_owner_filter():
    with _session() as db:
        p1 = ProjectDB(title="A", project_name="a", owner="owner@x.com", is_active=True)
        p2 = ProjectDB(title="B", project_name="b", owner="other@x.com", is_active=True)
        db.add(p1)
        db.add(p2)
        db.commit()
        db.refresh(p1)
        db.refresh(p2)

        db.add(
            AuditScheduleDB(
                project_id=p1.id,
                target_url="https://a.example/",
                is_active=True,
                last_status="scheduled",
            )
        )
        db.add(
            AuditScheduleDB(
                project_id=p2.id,
                target_url="https://b.example/",
                is_active=True,
                last_status="scheduled",
            )
        )
        db.add(
            AuditScheduleDB(
                project_id=p1.id,
                target_url="https://a.example/old",
                is_active=False,
                last_status="completed",
            )
        )
        db.commit()

        assert audit_queries.count_audit_schedules(db, owner_email="OWNER@x.com") == 2
        assert (
            audit_queries.count_audit_schedules(
                db, owner_email="owner@x.com", is_active=True
            )
            == 1
        )
        page = audit_queries.list_audit_schedules_page(
            db, owner_email="owner@x.com", is_active=True, offset=0, limit=10
        )
        assert len(page) == 1
        assert page[0].target_url.endswith("a.example/")


def test_sql_pagination_offset():
    with _session() as db:
        project = ProjectDB(title="P", project_name="p", owner="o@x.com", is_active=True)
        db.add(project)
        db.commit()
        db.refresh(project)
        for idx in range(5):
            db.add(
                AuditScheduleDB(
                    project_id=project.id,
                    target_url=f"https://example.com/{idx}",
                    is_active=True,
                )
            )
        db.commit()

        total = audit_queries.count_audit_schedules(db, project_id=project.id)
        assert total == 5
        page = audit_queries.list_audit_schedules_page(
            db, project_id=project.id, offset=2, limit=2
        )
        assert len(page) == 2


def test_list_audits_by_session_ids_batches():
    with _session() as db:
        project = ProjectDB(title="P", project_name="p", owner="o@x.com", is_active=True)
        db.add(project)
        db.commit()
        db.refresh(project)
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="sess-1",
                url="https://example.com/",
                overall_status="COMPLETED",
                total_scenarios=3,
                failed_scenarios=1,
            )
        )
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="sess-2",
                url="https://example.com/2",
                overall_status="RUNNING",
            )
        )
        db.commit()

        found = audit_queries.list_audits_by_session_ids(db, ["sess-1", "missing", "sess-2"])
        assert set(found.keys()) == {"sess-1", "sess-2"}
        assert found["sess-1"].total_scenarios == 3


def test_reconcile_running_only_uses_session_batch():
    with _session() as db:
        project = ProjectDB(title="P", project_name="p", owner="o@x.com", is_active=True)
        db.add(project)
        db.commit()
        db.refresh(project)

        running = AuditScheduleDB(
            project_id=project.id,
            target_url="https://example.com/run",
            is_active=True,
            last_status="running",
            last_audit_session_id="sess-run",
        )
        completed = AuditScheduleDB(
            project_id=project.id,
            target_url="https://example.com/done",
            is_active=True,
            last_status="completed",
            last_audit_session_id="sess-done",
        )
        db.add(running)
        db.add(completed)
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="sess-run",
                url="https://example.com/run",
                overall_status="COMPLETED",
                total_scenarios=10,
                failed_scenarios=0,
                technical_details={
                    "page_scan_outcomes": [{"ok": True, "scenario_count": 10}],
                    "validation_summary": {"reason": "ok"},
                },
            )
        )
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="sess-done",
                url="https://example.com/done",
                overall_status="FAIL",
                total_scenarios=0,
                failed_scenarios=0,
            )
        )
        db.commit()
        db.refresh(running)
        db.refresh(completed)

        with patch(
            "db.query.audit_queries.list_audits_by_session_ids",
            wraps=audit_queries.list_audits_by_session_ids,
        ) as batched:
            resolved = _reconcile_schedule_statuses(db, [running, completed])

        batched.assert_called_once()
        called_ids = list(batched.call_args.args[1])
        assert called_ids == ["sess-run"]
        assert resolved[int(running.id)]["status"] == "completed"
        assert resolved[int(completed.id)]["status"] == "completed"
        assert resolved[int(completed.id)]["total_scenarios"] is None
        db.refresh(running)
        assert running.last_status == "completed"


def test_reconcile_skips_terminal_without_audit_lookup():
    schedule = SimpleNamespace(
        id=9,
        last_status="failed",
        last_audit_session_id="sess-x",
        project_id=1,
        target_url="https://example.com/",
        last_run_at=None,
    )
    db = MagicMock()
    with patch(
        "db.query.audit_queries.list_audits_by_session_ids",
        return_value={},
    ) as batched:
        resolved = _reconcile_schedule_statuses(db, [schedule])
    batched.assert_called_once_with(db, [])
    assert resolved[9]["status"] == "failed"
    db.commit.assert_not_called()

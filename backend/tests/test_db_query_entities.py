"""Smoke tests for Step 1.4 db/query entity modules."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from db.query import activity_queries
from db.query import audit_queries
from db.query import deploy_request_queries
from db.query import project_queries
from db.query import user_queries
from models import (
    ActivityLogDB,
    AuditDB,
    AuditScheduleDB,
    DeployRequestDB,
    ProjectDB,
    UserDB,
)


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_project_queries_list_and_get():
    with _session() as db:
        p = ProjectDB(title="P1", project_name="p1", owner="a@x.com", is_active=True)
        db.add(p)
        db.commit()
        db.refresh(p)

        rows = project_queries.list_projects(db, owner="a@x.com")
        assert len(rows) == 1
        assert project_queries.get_project_by_id(db, p.id).id == p.id


def test_user_queries_email_ci_and_list():
    with _session() as db:
        u = UserDB(name="Ada", email="Ada@Example.com", role="admin", hashed_password="x")
        db.add(u)
        db.commit()

        found = user_queries.get_user_by_email_ci(db, "ada@example.com")
        assert found is not None
        assert found.email == "Ada@Example.com"
        assert user_queries.count_users(db) == 1


def test_activity_queries_insert_and_list():
    with _session() as db:
        activity_queries.insert_activity(
            db,
            actor_user_id=1,
            actor_email="a@x.com",
            category="project",
            action="CREATE",
            description="created",
        )
        rows = activity_queries.list_activity(db, category="project")
        assert len(rows) == 1
        assert rows[0].action == "CREATE"


def test_audit_queries_list_and_due_schedules():
    with _session() as db:
        audit = AuditDB(project_id=1, project_name="p", status="COMPLETED")
        db.add(audit)
        now = datetime.now(timezone.utc)
        due = AuditScheduleDB(
            project_id=1,
            target_url="https://example.com/due",
            is_active=True,
            next_run_at=now,
        )
        future = AuditScheduleDB(
            project_id=1,
            target_url="https://example.com/future",
            is_active=True,
            next_run_at=now.replace(year=now.year + 1),
        )
        db.add(due)
        db.add(future)
        db.commit()

        rows, total = audit_queries.list_audits(db, project_id=1)
        assert total == 1
        assert len(rows) == 1
        due_rows = audit_queries.list_due_audit_schedules(db, now)
        assert len(due_rows) == 1
        assert due_rows[0].target_url.endswith("/due")


def test_deploy_request_queries_list():
    with _session() as db:
        req = DeployRequestDB(
            project_id=1,
            config_id=1,
            action="heal",
            status="pending",
            requested_by_email="dev@x.com",
            requested_by_user_id=7,
        )
        db.add(req)
        db.commit()

        all_rows = deploy_request_queries.list_deploy_requests(db, project_id=1)
        assert len(all_rows) == 1
        own = deploy_request_queries.list_deploy_requests(
            db, requested_by_email_ci="dev@x.com"
        )
        assert len(own) == 1

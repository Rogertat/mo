"""Phase 03 — schedule CRUD validation, next_run_at, soft-delete, logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from models import AnalyticsPresenceAuditDB, AuditScheduleDB, ProjectDB


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_require_schedule_scan_type_accepts_all_engines():
    from core.audit.schedule_crud import require_schedule_scan_type

    for value in ("tag_scan", "page_scan", "deep_scan", " PAGE_SCAN "):
        assert require_schedule_scan_type(value) in {
            "tag_scan",
            "page_scan",
            "deep_scan",
        }


def test_require_schedule_scan_type_rejects_missing_and_invalid():
    from core.audit.schedule_crud import require_schedule_scan_type

    with pytest.raises(ValueError, match="required"):
        require_schedule_scan_type(None)
    with pytest.raises(ValueError, match="required"):
        require_schedule_scan_type("  ")
    with pytest.raises(ValueError, match="Unsupported"):
        require_schedule_scan_type("legacy")


def test_normalize_scan_type_for_update_rejects_clear():
    from core.audit.schedule_crud import normalize_scan_type_for_update

    assert normalize_scan_type_for_update("deep_scan") == "deep_scan"
    with pytest.raises(ValueError, match="cannot be cleared"):
        normalize_scan_type_for_update("")
    with pytest.raises(ValueError, match="cannot be cleared"):
        normalize_scan_type_for_update(None)
    with pytest.raises(ValueError, match="Unsupported"):
        normalize_scan_type_for_update("nope")


def test_audit_schedule_create_schema_requires_scan_type():
    from pydantic import ValidationError

    from models.audit_schemas import AuditScheduleCreate

    with pytest.raises(ValidationError):
        AuditScheduleCreate(
            project_id=1,
            target_url="https://example.com/",
            schedule_type="interval_days",
            interval_days=1,
        )

    created = AuditScheduleCreate(
        project_id=1,
        target_url="https://example.com/",
        schedule_type="interval_days",
        interval_days=1,
        scan_type="page_scan",
        audit_type="gtm",
    )
    assert created.scan_type == "page_scan"


@pytest.mark.parametrize(
    "platform,scan_type",
    [
        ("launch", "tag_scan"),
        ("gtm", "page_scan"),
        ("aep_websdk", "deep_scan"),
    ],
)
def test_create_next_run_at_and_platforms_matrix(platform, scan_type):
    from core.audit.schedule_crud import (
        compute_create_next_run_at,
        require_schedule_scan_type,
    )

    assert require_schedule_scan_type(scan_type) == scan_type
    now = datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc)
    run_at = now + timedelta(hours=2)
    assert (
        compute_create_next_run_at(
            schedule_type="once", run_at=run_at, now=now
        )
        == run_at
    )
    assert (
        compute_create_next_run_at(
            schedule_type="interval_days", run_at=None, now=now
        )
        == now
    )
    assert platform in {"launch", "gtm", "aep_websdk"}


def test_update_timing_recalculates_next_run_at():
    from core.audit.schedule_crud import compute_update_next_run_at

    now = datetime(2026, 8, 10, 12, 0, tzinfo=timezone.utc)
    old_next = now + timedelta(days=1)
    new_run = now + timedelta(hours=3)

    once_active = compute_update_next_run_at(
        schedule_type="once",
        is_active=True,
        run_at=new_run,
        interval_days=None,
        existing_next_run_at=old_next,
        now=now,
    )
    assert once_active == new_run

    once_inactive = compute_update_next_run_at(
        schedule_type="once",
        is_active=False,
        run_at=new_run,
        interval_days=None,
        existing_next_run_at=old_next,
        now=now,
    )
    assert once_inactive is None

    interval_keeps_existing = compute_update_next_run_at(
        schedule_type="interval_days",
        is_active=True,
        run_at=None,
        interval_days=7,
        existing_next_run_at=old_next,
        now=now,
    )
    assert interval_keeps_existing == old_next

    interval_uses_run_at = compute_update_next_run_at(
        schedule_type="interval_days",
        is_active=True,
        run_at=new_run,
        interval_days=7,
        existing_next_run_at=old_next,
        now=now,
    )
    assert interval_uses_run_at == new_run


def test_deactivate_preserves_historical_audits():
    """Soft-delete must not DELETE analytics_presence_audits rows."""
    with _session() as db:
        project = ProjectDB(
            title="P", project_name="p", owner="o@x.com", is_active=True
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        schedule = AuditScheduleDB(
            project_id=project.id,
            target_url="https://example.com/",
            audit_type="gtm",
            scan_type="page_scan",
            schedule_type="interval_days",
            interval_days=1,
            next_run_at=datetime.now(timezone.utc) + timedelta(days=1),
            is_active=True,
            last_status="scheduled",
            last_audit_session_id="audit_hist_1",
        )
        db.add(schedule)
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="audit_hist_1",
                url="https://example.com/",
                overall_status="PASS",
                total_scenarios=2,
                failed_scenarios=0,
            )
        )
        db.add(
            AnalyticsPresenceAuditDB(
                project_id=project.id,
                audit_session_id="audit_hist_2",
                url="https://example.com/old",
                overall_status="FAIL",
                total_scenarios=1,
                failed_scenarios=1,
            )
        )
        db.commit()
        db.refresh(schedule)

        before_count = len(db.exec(select(AnalyticsPresenceAuditDB)).all())
        assert before_count == 2

        from controllers.base_controller import _soft_deactivate_audit_schedule

        user = SimpleNamespace(id=1, email="admin@x.com", role="admin", name="A")
        with patch("controllers.base_controller.log_activity"):
            result = _soft_deactivate_audit_schedule(db, schedule, current_user=user)

        assert result["is_active"] is False
        assert result["last_status"] == "cancelled"

        after = db.exec(select(AnalyticsPresenceAuditDB)).all()
        assert len(after) == before_count
        statuses = {a.audit_session_id: a.overall_status for a in after}
        assert statuses["audit_hist_1"] == "PASS"
        assert statuses["audit_hist_2"] == "FAIL"

        refreshed = db.get(AuditScheduleDB, schedule.id)
        assert refreshed is not None
        assert refreshed.is_active is False


def test_cancel_linked_running_audit_on_stop_does_not_delete_row():
    with _session() as db:
        project = ProjectDB(
            title="P", project_name="p", owner="o@x.com", is_active=True
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        schedule = AuditScheduleDB(
            project_id=project.id,
            target_url="https://example.com/",
            audit_type="launch",
            scan_type="tag_scan",
            schedule_type="once",
            run_at=datetime.now(timezone.utc) + timedelta(hours=1),
            next_run_at=datetime.now(timezone.utc) + timedelta(hours=1),
            is_active=True,
            last_status="triggered",
            last_audit_session_id="audit_running",
        )
        db.add(schedule)
        running = AnalyticsPresenceAuditDB(
            project_id=project.id,
            audit_session_id="audit_running",
            url="https://example.com/",
            overall_status="RUNNING",
        )
        db.add(running)
        db.commit()
        db.refresh(schedule)

        from controllers.base_controller import _cancel_running_audit_for_stopped_schedule

        with patch(
            "controllers.base_controller.AuditOrchestrator.cancel_audit"
        ) as cancel:
            cancelled = _cancel_running_audit_for_stopped_schedule(db, schedule)
            cancel.assert_called_once_with("audit_running")

        assert cancelled is not None
        assert cancelled.overall_status == "CANCELLED"
        assert db.get(AnalyticsPresenceAuditDB, cancelled.id) is not None
        assert len(db.exec(select(AnalyticsPresenceAuditDB)).all()) == 1


def test_log_schedule_crud_includes_required_fields():
    from core.audit import schedule_crud as mod

    events = []

    def _capture(event, trace, *, level=None):
        events.append((event, dict(trace)))

    with patch.object(mod, "log_audit_trace", side_effect=_capture):
        mod.log_schedule_crud(
            "schedule_create",
            operation="create",
            schedule_id=9,
            project_id=3,
            platform="gtm",
            scan_type="page_scan",
            status="scheduled",
            database_operation="INSERT",
            execution_source="UI",
            next_run_at=datetime(2026, 8, 11, tzinfo=timezone.utc),
        )
        mod.log_schedule_crud(
            "schedule_update",
            operation="update",
            schedule_id=9,
            project_id=3,
            changed_fields=["run_at", "next_run_at"],
            status="ok",
            database_operation="UPDATE",
        )
        mod.log_schedule_crud(
            "schedule_deactivate",
            operation="delete",
            schedule_id=9,
            project_id=3,
            status="inactive",
            database_operation="UPDATE",
        )
        mod.log_schedule_crud(
            "schedule_read",
            operation="read",
            project_id=3,
            status="ok",
            count=2,
        )

    by_event = {e: t for e, t in events}
    assert by_event["schedule_create"]["operation"] == "create"
    assert by_event["schedule_create"]["schedule_id"] == 9
    assert by_event["schedule_create"]["database_operation"] == "INSERT"
    assert by_event["schedule_create"]["execution_source"] == "UI"
    assert by_event["schedule_update"]["changed_fields"] == ["run_at", "next_run_at"]
    assert by_event["schedule_deactivate"]["operation"] == "delete"
    assert by_event["schedule_deactivate"]["status"] == "inactive"
    assert by_event["schedule_read"]["count"] == 2


def test_apply_update_rejects_clearing_scan_type():
    from fastapi import HTTPException

    from controllers.base_controller import _apply_audit_schedule_update_fields
    from models.audit_schemas import AuditScheduleUpdate

    schedule = AuditScheduleDB(
        project_id=1,
        target_url="https://example.com/",
        scan_type="page_scan",
        schedule_type="interval_days",
        interval_days=1,
        is_active=True,
    )
    with pytest.raises(HTTPException) as exc:
        _apply_audit_schedule_update_fields(
            schedule,
            AuditScheduleUpdate(scan_type=""),
            schedule_id=1,
        )
    assert exc.value.status_code == 400
    assert "cannot be cleared" in str(exc.value.detail)

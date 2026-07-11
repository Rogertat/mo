import asyncio
import logging
import uuid
from datetime import datetime
from datetime import timedelta
from typing import Optional

from sqlmodel import Session, select

from database import engine
from models import AnalyticsPresenceAuditDB, AuditScheduleDB, ProjectDB, utc_now
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


SCHEDULER_POLL_SECONDS = 30


def _compute_next_run_at(schedule: AuditScheduleDB) -> Optional[datetime]:
    now = utc_now()
    if schedule.schedule_type == "once":
        return None
    if schedule.schedule_type == "interval_days" and schedule.interval_days and schedule.interval_days > 0:
        base = schedule.next_run_at or now
        return base + timedelta(days=schedule.interval_days)
    return None


def _start_scheduled_audit(session: Session, schedule: AuditScheduleDB) -> str:
    """
    Create an audit record and trigger the existing background worker.
    Returns audit_session_id.
    """
    from controllers.base_controller import _run_audit_in_thread  # local import to avoid circular import at module load

    audit_session_id = f"audit_{uuid.uuid4()}"
    audit_record = AnalyticsPresenceAuditDB(
        audit_session_id=audit_session_id,
        project_id=schedule.project_id,
        url=schedule.target_url,
        overall_status="RUNNING",
        health_score=0,
        total_scenarios=0,
        passed_scenarios=0,
        failed_scenarios=0,
        warning_scenarios=0,
        recommendations=["Scheduled audit in progress..."],
    )
    session.add(audit_record)
    session.commit()
    session.refresh(audit_record)

    req = AnalyticsPresenceAuditRequest(
        project_id=schedule.project_id,
        url=schedule.target_url,
        audit_depth=schedule.audit_depth or "single",
        audit_type=schedule.audit_type or "launch",
    )
    loop = asyncio.get_running_loop()
    loop.run_in_executor(None, _run_audit_in_thread, req, audit_session_id, audit_record.id)
    return audit_session_id


async def process_due_schedules_once() -> None:
    now = utc_now()
    with Session(engine) as session:
        due_statement = (
            select(AuditScheduleDB)
            .where(
                AuditScheduleDB.is_active == True,
                AuditScheduleDB.next_run_at.is_not(None),
                AuditScheduleDB.next_run_at <= now,
            )
            .order_by(AuditScheduleDB.next_run_at.asc())
            .limit(50)
        )
        due_schedules = session.exec(due_statement).all()
        if not due_schedules:
            return

        for schedule in due_schedules:
            project = session.get(ProjectDB, schedule.project_id)
            if not project or not project.is_active:
                schedule.is_active = False
                schedule.last_status = "project_inactive"
                schedule.updated_date = utc_now()
                session.add(schedule)
                continue

            try:
                _start_scheduled_audit(session, schedule)
                schedule.last_run_at = utc_now()
                schedule.last_status = "triggered"
                schedule.next_run_at = _compute_next_run_at(schedule)
                if schedule.schedule_type == "once":
                    schedule.is_active = False
            except Exception as exc:
                logger.exception("Failed to trigger scheduled audit id=%s: %s", schedule.id, exc)
                schedule.last_status = "trigger_failed"
                schedule.next_run_at = _compute_next_run_at(schedule)
            finally:
                schedule.updated_date = utc_now()
                session.add(schedule)

        session.commit()


async def scheduler_loop(stop_event: asyncio.Event) -> None:
    logger.info("Audit scheduler loop started")
    while not stop_event.is_set():
        try:
            await process_due_schedules_once()
            try:
                from core.quick_scan.status_manager import scan_status_manager

                scan_status_manager.cleanup_old_sessions(max_age_hours=24)
            except Exception as cleanup_exc:
                logger.debug("Quick scan session cleanup skipped: %s", cleanup_exc)
        except Exception as exc:
            logger.exception("Audit scheduler iteration failed: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=SCHEDULER_POLL_SECONDS)
        except asyncio.TimeoutError:
            continue
    logger.info("Audit scheduler loop stopped")


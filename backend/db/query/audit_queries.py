"""Legacy AuditDB + AuditScheduleDB query helpers (architecture §15.4).

Analytics-presence audit list/group helpers live in ``analytics_presence_queries``.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import func
from sqlmodel import Session, desc, select

from models import AuditDB, AuditScheduleDB


def get_audit(db: Session, audit_id: int) -> Optional[AuditDB]:
    return db.get(AuditDB, audit_id)


def list_audits(
    db: Session,
    *,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> Tuple[List[AuditDB], int]:
    """Return (page rows, total count matching filters)."""
    statement = select(AuditDB)
    if project_id:
        statement = statement.where(AuditDB.project_id == project_id)
    if status:
        statement = statement.where(AuditDB.status == status)

    total_audits = list(db.exec(statement).all())
    total_count = len(total_audits)

    page_statement = statement.offset(skip).limit(limit).order_by(desc(AuditDB.created_date))
    audits = list(db.exec(page_statement).all())
    return audits, total_count


def list_audits_for_project(db: Session, project_id: int) -> List[AuditDB]:
    statement = (
        select(AuditDB)
        .where(AuditDB.project_id == project_id)
        .order_by(desc(AuditDB.created_date))
    )
    return list(db.exec(statement).all())


def get_audit_schedule(db: Session, schedule_id: int) -> Optional[AuditScheduleDB]:
    return db.get(AuditScheduleDB, schedule_id)


def list_audit_schedules_for_project(
    db: Session,
    project_id: int,
    *,
    is_active: Optional[bool] = None,
) -> List[AuditScheduleDB]:
    statement = select(AuditScheduleDB).where(AuditScheduleDB.project_id == project_id)
    if is_active is True:
        statement = statement.where(AuditScheduleDB.is_active == True)  # noqa: E712
    elif is_active is False:
        statement = statement.where(AuditScheduleDB.is_active == False)  # noqa: E712
    statement = statement.order_by(desc(AuditScheduleDB.created_date))
    return list(db.exec(statement).all())


def list_audit_schedules(
    db: Session,
    *,
    project_ids: Optional[List[int]] = None,
    is_active: Optional[bool] = None,
    limit: int = 200,
) -> List[AuditScheduleDB]:
    statement = select(AuditScheduleDB)
    if project_ids is not None:
        if not project_ids:
            return []
        statement = statement.where(AuditScheduleDB.project_id.in_(project_ids))
    if is_active is True:
        statement = statement.where(AuditScheduleDB.is_active == True)  # noqa: E712
    elif is_active is False:
        statement = statement.where(AuditScheduleDB.is_active == False)  # noqa: E712
    statement = statement.order_by(desc(AuditScheduleDB.created_date)).limit(max(1, min(int(limit or 200), 500)))
    return list(db.exec(statement).all())


def list_schedules_for_project_delete(db: Session, project_id: int) -> List[AuditScheduleDB]:
    statement = select(AuditScheduleDB).where(AuditScheduleDB.project_id == project_id)
    return list(db.exec(statement).all())


def count_active_audit_schedules(db: Session) -> int:
    """Count rows in ``audit_schedules`` with ``is_active=true``."""
    statement = (
        select(func.count())
        .select_from(AuditScheduleDB)
        .where(AuditScheduleDB.is_active == True)  # noqa: E712
    )
    return int(db.exec(statement).one())


def list_due_audit_schedules(
    db: Session,
    now: datetime,
    *,
    limit: int = 50,
) -> List[AuditScheduleDB]:
    statement = (
        select(AuditScheduleDB)
        .where(
            AuditScheduleDB.is_active == True,  # noqa: E712
            AuditScheduleDB.next_run_at.is_not(None),
            AuditScheduleDB.next_run_at <= now,
        )
        .order_by(AuditScheduleDB.next_run_at.asc())
        .limit(limit)
    )
    return list(db.exec(statement).all())

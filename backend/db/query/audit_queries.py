"""Legacy AuditDB + AuditScheduleDB query helpers (architecture §15.4).

Analytics-presence audit list/group helpers live in ``analytics_presence_queries``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func
from sqlmodel import Session, desc, select

from models import AnalyticsPresenceAuditDB, AuditDB, AuditScheduleDB, ProjectDB


def _normalize_owner_email(owner_email: Optional[str]) -> Optional[str]:
    value = str(owner_email or "").strip().lower()
    return value or None


def _apply_schedule_list_filters(
    statement,
    *,
    project_ids: Optional[Sequence[int]] = None,
    project_id: Optional[int] = None,
    owner_email: Optional[str] = None,
    is_active: Optional[bool] = None,
):
    """Shared WHERE / JOIN clauses for schedule list + count."""
    owner_norm = _normalize_owner_email(owner_email)
    if owner_norm is not None:
        statement = statement.join(
            ProjectDB, ProjectDB.id == AuditScheduleDB.project_id
        ).where(
            func.lower(func.trim(ProjectDB.owner)) == owner_norm,
            ProjectDB.is_active == True,  # noqa: E712
        )
    if project_id is not None:
        statement = statement.where(AuditScheduleDB.project_id == int(project_id))
    if project_ids is not None:
        ids = [int(pid) for pid in project_ids if pid is not None]
        if not ids:
            return None
        statement = statement.where(AuditScheduleDB.project_id.in_(ids))
    if is_active is True:
        statement = statement.where(AuditScheduleDB.is_active == True)  # noqa: E712
    elif is_active is False:
        statement = statement.where(AuditScheduleDB.is_active == False)  # noqa: E712
    return statement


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
    statement = _apply_schedule_list_filters(
        select(AuditScheduleDB),
        project_id=project_id,
        is_active=is_active,
    )
    if statement is None:
        return []
    statement = statement.order_by(desc(AuditScheduleDB.created_date))
    return list(db.exec(statement).all())


def list_audit_schedules(
    db: Session,
    *,
    project_ids: Optional[List[int]] = None,
    is_active: Optional[bool] = None,
    limit: int = 200,
) -> List[AuditScheduleDB]:
    statement = _apply_schedule_list_filters(
        select(AuditScheduleDB),
        project_ids=project_ids,
        is_active=is_active,
    )
    if statement is None:
        return []
    capped = max(1, min(int(limit or 200), 500))
    statement = statement.order_by(desc(AuditScheduleDB.created_date)).limit(capped)
    return list(db.exec(statement).all())


def count_audit_schedules(
    db: Session,
    *,
    project_ids: Optional[Sequence[int]] = None,
    project_id: Optional[int] = None,
    owner_email: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> int:
    """Count schedules matching list filters (SQL-side; supports owner join)."""
    statement = _apply_schedule_list_filters(
        select(func.count()).select_from(AuditScheduleDB),
        project_ids=project_ids,
        project_id=project_id,
        owner_email=owner_email,
        is_active=is_active,
    )
    if statement is None:
        return 0
    return int(db.exec(statement).one())


def list_audit_schedules_page(
    db: Session,
    *,
    project_ids: Optional[Sequence[int]] = None,
    project_id: Optional[int] = None,
    owner_email: Optional[str] = None,
    is_active: Optional[bool] = None,
    offset: int = 0,
    limit: int = 50,
) -> List[AuditScheduleDB]:
    """Paginated schedule list (SQL offset/limit; optional owner join)."""
    statement = _apply_schedule_list_filters(
        select(AuditScheduleDB),
        project_ids=project_ids,
        project_id=project_id,
        owner_email=owner_email,
        is_active=is_active,
    )
    if statement is None:
        return []
    page_size = max(1, min(int(limit or 50), 500))
    page_offset = max(0, int(offset or 0))
    statement = (
        statement.order_by(desc(AuditScheduleDB.created_date))
        .offset(page_offset)
        .limit(page_size)
    )
    return list(db.exec(statement).all())


def list_audits_by_session_ids(
    db: Session,
    session_ids: Sequence[str],
) -> Dict[str, AnalyticsPresenceAuditDB]:
    """Batch-load presence audits keyed by ``audit_session_id``."""
    ids = [str(sid).strip() for sid in session_ids if str(sid or "").strip()]
    if not ids:
        return {}
    # Preserve order while uniquifying for a stable IN clause.
    unique_ids = list(dict.fromkeys(ids))
    rows = list(
        db.exec(
            select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id.in_(unique_ids)
            )
        ).all()
    )
    return {str(row.audit_session_id): row for row in rows if row.audit_session_id}


def list_schedules_for_project_delete(db: Session, project_id: int) -> List[AuditScheduleDB]:
    statement = select(AuditScheduleDB).where(AuditScheduleDB.project_id == project_id)
    return list(db.exec(statement).all())


def count_active_audit_schedules(db: Session) -> int:
    """Count rows in ``audit_schedules`` with ``is_active=true``."""
    return count_audit_schedules(db, is_active=True)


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

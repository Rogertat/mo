"""Deploy request + recheck query helpers (architecture §15.4)."""

from __future__ import annotations

from typing import List, Optional

from sqlalchemy import or_
from sqlmodel import Session, desc, select

from models import DeployRequestDB, DeployRequestRecheckDB


def get_deploy_request(db: Session, request_id: int) -> Optional[DeployRequestDB]:
    return db.get(DeployRequestDB, request_id)


def list_deploy_requests(
    db: Session,
    *,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    requested_by_user_id: Optional[int] = None,
    requested_by_email_ci: Optional[str] = None,
) -> List[DeployRequestDB]:
    """List deploy requests with optional ownership / status filters."""
    from sqlalchemy import func

    statement = select(DeployRequestDB)
    if project_id is not None:
        statement = statement.where(DeployRequestDB.project_id == project_id)
    if status:
        statement = statement.where(DeployRequestDB.status == status.strip().lower())

    if requested_by_user_id is not None or requested_by_email_ci is not None:
        own_filters = []
        if requested_by_email_ci is not None:
            email = requested_by_email_ci.strip().lower()
            own_filters.append(func.lower(DeployRequestDB.requested_by_email) == email)
        if requested_by_user_id is not None:
            own_filters.append(
                DeployRequestDB.requested_by_user_id == requested_by_user_id
            )
        if own_filters:
            statement = statement.where(or_(*own_filters))

    statement = statement.order_by(desc(DeployRequestDB.created_at))
    return list(db.exec(statement).all())


def list_approved_deploy_requests(db: Session) -> List[DeployRequestDB]:
    from core.governance.deploy_request import APPROVED

    return list(
        db.exec(
            select(DeployRequestDB)
            .where(DeployRequestDB.status == APPROVED)
            .order_by(DeployRequestDB.updated_at)
        ).all()
    )


def list_rechecks_for_request(
    db: Session,
    request_id: int,
) -> List[DeployRequestRecheckDB]:
    return list(
        db.exec(
            select(DeployRequestRecheckDB)
            .where(DeployRequestRecheckDB.deploy_request_id == request_id)
            .order_by(desc(DeployRequestRecheckDB.created_at))
        ).all()
    )


def get_latest_recheck(
    db: Session,
    request_id: int,
) -> Optional[DeployRequestRecheckDB]:
    return db.exec(
        select(DeployRequestRecheckDB)
        .where(DeployRequestRecheckDB.deploy_request_id == request_id)
        .order_by(desc(DeployRequestRecheckDB.created_at))
    ).first()


def list_interrupted_running_requests(db: Session) -> List[DeployRequestDB]:
    from core.governance.deploy_request import RUN_RUNNING

    return list(
        db.exec(
            select(DeployRequestDB)
            .where(DeployRequestDB.implementation_id.is_not(None))
            .where(DeployRequestDB.implementation_id != "")
            .where(
                or_(
                    DeployRequestDB.run_status.is_(None),
                    DeployRequestDB.run_status == RUN_RUNNING,
                )
            )
        ).all()
    )

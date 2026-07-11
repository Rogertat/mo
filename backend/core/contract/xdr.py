"""XDR / tracking contract helpers — KPIs, metrics, events, project_complete_details.

Not part of the Goals stage (architecture §6.1). Controllers keep HTTP;
this module is the Step 1 seam for XDR persistence helpers.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session, select

from models import ProjectCompleteDetailsDB


class XdrManager:
    """Load/save project_complete_details (XDR tracking contract payload)."""

    def get_complete_details(
        self,
        session: Session,
        project_id: int,
    ) -> Optional[ProjectCompleteDetailsDB]:
        return session.exec(
            select(ProjectCompleteDetailsDB)
            .where(ProjectCompleteDetailsDB.project_id == project_id)
            .where(ProjectCompleteDetailsDB.is_active == True)  # noqa: E712
            .order_by(ProjectCompleteDetailsDB.updated_date.desc())
        ).first()

    def save_complete_details(
        self,
        session: Session,
        row: ProjectCompleteDetailsDB,
    ) -> ProjectCompleteDetailsDB:
        session.add(row)
        session.commit()
        session.refresh(row)
        return row


def get_xdr_manager() -> XdrManager:
    return XdrManager()


def save_complete_details(session: Session, row: ProjectCompleteDetailsDB) -> ProjectCompleteDetailsDB:
    return get_xdr_manager().save_complete_details(session, row)

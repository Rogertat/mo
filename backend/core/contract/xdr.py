"""XDR / tracking contract helpers — KPIs, metrics, events, project_complete_details.

Not part of the Goals stage (architecture §6.1). Controllers keep HTTP;
this module is the Step 1 seam for XDR persistence helpers.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from models import ProjectCompleteDetailsDB

__all__ = ["XdrManager", "get_xdr_manager", "save_complete_details"]


class XdrManager:
    """Load/save project_complete_details (XDR tracking contract payload)."""

    def get_complete_details(
        self,
        session: Session,
        project_id: int,
        *,
        active_only: bool = False,
    ) -> Optional[ProjectCompleteDetailsDB]:
        statement = select(ProjectCompleteDetailsDB).where(
            ProjectCompleteDetailsDB.project_id == project_id
        )
        if active_only:
            statement = statement.where(
                ProjectCompleteDetailsDB.is_active == True  # noqa: E712
            ).order_by(ProjectCompleteDetailsDB.updated_date.desc())
        return session.exec(statement).first()

    def save_complete_details(
        self,
        session: Session,
        row: ProjectCompleteDetailsDB,
        *,
        commit: bool = True,
    ) -> ProjectCompleteDetailsDB:
        session.add(row)
        if commit:
            session.commit()
            session.refresh(row)
        return row


def get_xdr_manager() -> XdrManager:
    return XdrManager()


def save_complete_details(
    session: Session,
    row: ProjectCompleteDetailsDB,
    *,
    commit: bool = True,
) -> ProjectCompleteDetailsDB:
    return get_xdr_manager().save_complete_details(session, row, commit=commit)

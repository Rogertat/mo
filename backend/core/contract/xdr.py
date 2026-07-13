"""XDR / tracking contract helpers — KPIs, metrics, events, project_complete_details.

Not part of the Goals stage (architecture §6.1). Controllers keep HTTP;
this module is the Step 1 seam for XDR persistence helpers.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session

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
        from db.query.project_queries import get_complete_details_by_project

        return get_complete_details_by_project(
            session, project_id, active_only=active_only
        )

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

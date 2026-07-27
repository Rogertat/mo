"""DB helpers for white-label configuration."""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session, select

from models.base import utc_now
from models.white_label import WhiteLabelConfigDB

ACTIVE_SLOT = "active"


def get_active_config(session: Session) -> Optional[WhiteLabelConfigDB]:
    return session.exec(
        select(WhiteLabelConfigDB).where(WhiteLabelConfigDB.slot == ACTIVE_SLOT)
    ).first()


def upsert_active_config(
    session: Session,
    *,
    config: Dict[str, Any],
    schema_version: int = 1,
    notes: Optional[str] = None,
    user_id: Optional[int] = None,
    user_email: Optional[str] = None,
) -> WhiteLabelConfigDB:
    row = get_active_config(session)
    now = utc_now()
    if row is None:
        row = WhiteLabelConfigDB(slot=ACTIVE_SLOT)
        session.add(row)

    row.schema_version = int(schema_version)
    row.config_json = config
    if notes is not None:
        row.notes = notes
    row.updated_at = now
    row.updated_by_user_id = user_id
    row.updated_by_email = user_email
    session.add(row)
    session.commit()
    session.refresh(row)
    return row

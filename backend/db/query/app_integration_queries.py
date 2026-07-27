"""DB helpers for App Integration connections and logs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from models.app_integration import AppIntegrationConnectionDB, AppIntegrationLogDB
from models.base import utc_now


def list_connections(session: Session) -> List[AppIntegrationConnectionDB]:
    return list(session.exec(select(AppIntegrationConnectionDB)).all())


def get_connection(session: Session, integration_key: str) -> Optional[AppIntegrationConnectionDB]:
    key = str(integration_key or "").strip().lower()
    return session.exec(
        select(AppIntegrationConnectionDB).where(
            AppIntegrationConnectionDB.integration_key == key
        )
    ).first()


def upsert_connection(
    session: Session,
    *,
    integration_key: str,
    status: str,
    credentials: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    user_id: Optional[int] = None,
    user_email: Optional[str] = None,
    clear_credentials: bool = False,
) -> AppIntegrationConnectionDB:
    key = str(integration_key or "").strip().lower()
    row = get_connection(session, key)
    now = utc_now()
    if row is None:
        row = AppIntegrationConnectionDB(integration_key=key)
        session.add(row)

    row.status = status
    row.updated_at = now
    row.last_synced_at = now if status == "connected" else row.last_synced_at
    row.updated_by_user_id = user_id
    row.updated_by_email = user_email
    if clear_credentials:
        row.credentials_json = None
        row.meta_json = None
    else:
        if credentials is not None:
            row.credentials_json = credentials
        if meta is not None:
            row.meta_json = meta
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def add_log(
    session: Session,
    *,
    integration_key: str,
    level: str,
    message: str,
    user_id: Optional[int] = None,
) -> AppIntegrationLogDB:
    row = AppIntegrationLogDB(
        integration_key=str(integration_key or "").strip().lower(),
        level=str(level or "info").lower(),
        message=str(message or "")[:4000],
        created_by_user_id=user_id,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def list_logs(
    session: Session,
    *,
    integration_key: Optional[str] = None,
    limit: int = 100,
) -> List[AppIntegrationLogDB]:
    stmt = select(AppIntegrationLogDB).order_by(AppIntegrationLogDB.created_at.desc())
    if integration_key:
        stmt = stmt.where(
            AppIntegrationLogDB.integration_key == str(integration_key).strip().lower()
        )
    stmt = stmt.limit(max(1, min(int(limit or 100), 500)))
    return list(session.exec(stmt).all())

"""Global activity logging for Settings Activity tab."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from sqlmodel import Session

from models import UserDB

logger = logging.getLogger(__name__)


def safe_json_string(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        try:
            return str(value)
        except Exception:
            return ""


def log_activity_for_actor(
    db: Session,
    *,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    category: str,
    action: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Best-effort activity write. Must never break the calling request."""
    try:
        from db.query.activity_queries import insert_activity

        insert_activity(
            db,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category=category,
            action=action,
            description=description,
            details=details,
            commit=True,
        )
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("[activity] failed to write activity: %s", e)


def actor_fields(actor: Optional[UserDB]) -> tuple[Optional[int], Optional[str]]:
    """Read actor id/email while the user may still be session-bound."""
    if not actor:
        return None, None
    try:
        return getattr(actor, "id", None), getattr(actor, "email", None)
    except Exception:
        return None, None


def log_activity(
    db: Session,
    *,
    actor: Optional[UserDB],
    category: str,
    action: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    actor_user_id, actor_email = actor_fields(actor)
    log_activity_for_actor(
        db,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        category=category,
        action=action,
        description=description,
        details=details,
    )


def log_activity_fresh_session(
    *,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    category: str,
    action: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Write activity using a new DB session (safe after request session close)."""
    try:
        from database import get_db_session

        with get_db_session() as db:
            log_activity_for_actor(
                db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category=category,
                action=action,
                description=description,
                details=details,
            )
    except Exception as e:
        logger.warning("[activity] failed to write activity (fresh session): %s", e)

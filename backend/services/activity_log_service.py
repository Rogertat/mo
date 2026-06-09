"""Global activity logging for Settings Activity tab."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from sqlmodel import Session

from models import ActivityLogDB, UserDB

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
        entry = ActivityLogDB(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category=str(category),
            action=str(action),
            description=str(description)[:500],
            details=details or None,
        )
        db.add(entry)
        db.commit()
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("[activity] failed to write activity: %s", e)


def log_activity(
    db: Session,
    *,
    actor: Optional[UserDB],
    category: str,
    action: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    log_activity_for_actor(
        db,
        actor_user_id=getattr(actor, "id", None) if actor else None,
        actor_email=getattr(actor, "email", None) if actor else None,
        category=category,
        action=action,
        description=description,
        details=details,
    )

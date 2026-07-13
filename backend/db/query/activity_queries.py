"""Activity log query helpers (architecture §15.4)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from sqlmodel import Session, desc, select

from models import ActivityLogDB


def insert_activity(
    db: Session,
    *,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    category: str,
    action: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
    commit: bool = True,
) -> ActivityLogDB:
    entry = ActivityLogDB(
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        category=str(category),
        action=str(action),
        description=str(description)[:500],
        details=details or None,
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry


def list_activity(
    db: Session,
    *,
    actor_user_id: Optional[int] = None,
    category: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
) -> List[ActivityLogDB]:
    statement = select(ActivityLogDB)
    if actor_user_id is not None:
        statement = statement.where(ActivityLogDB.actor_user_id == actor_user_id)
    if category and category != "all":
        statement = statement.where(ActivityLogDB.category == category)
    statement = statement.order_by(desc(ActivityLogDB.created_at)).offset(skip).limit(limit)
    return list(db.exec(statement).all())


def list_activity_by_categories(
    db: Session,
    categories: Sequence[str],
    *,
    limit: int = 5000,
) -> List[ActivityLogDB]:
    cats = [str(c) for c in categories if c]
    if not cats:
        return []
    statement = (
        select(ActivityLogDB)
        .where(ActivityLogDB.category.in_(cats))
        .order_by(ActivityLogDB.created_at)
        .limit(limit)
    )
    return list(db.exec(statement).all())

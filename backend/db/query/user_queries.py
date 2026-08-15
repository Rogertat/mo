"""User query helpers (architecture §15.4)."""

from __future__ import annotations

from typing import Iterable, List, Optional

from sqlalchemy import func
from sqlmodel import Session, desc, select

from models import UserDB


def get_user_by_id(db: Session, user_id: int) -> Optional[UserDB]:
    return db.get(UserDB, user_id)


def get_user_by_email(db: Session, email: str) -> Optional[UserDB]:
    """Exact email match (legacy auth path)."""
    statement = select(UserDB).where(UserDB.email == email)
    return db.exec(statement).first()


def get_user_by_email_ci(db: Session, email: str) -> Optional[UserDB]:
    """Case-insensitive email lookup."""
    normalized = str(email or "").strip().lower()
    if not normalized:
        return None
    statement = select(UserDB).where(func.lower(UserDB.email) == normalized)
    return db.exec(statement).first()


def list_users(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    role: Optional[str] = None,
) -> List[UserDB]:
    statement = select(UserDB)
    if role:
        statement = statement.where(UserDB.role == role)
    statement = statement.order_by(desc(UserDB.created_date)).offset(skip).limit(limit)
    return list(db.exec(statement).all())


def count_users(db: Session, role: Optional[str] = None) -> int:
    statement = select(UserDB)
    if role:
        statement = statement.where(UserDB.role == role)
    return len(list(db.exec(statement).all()))


def list_users_by_role(db: Session, role: str) -> List[UserDB]:
    statement = select(UserDB).where(UserDB.role == role)
    return list(db.exec(statement).all())


def list_users_by_roles(db: Session, roles: Iterable[str]) -> List[UserDB]:
    role_list = [str(r) for r in roles if r]
    if not role_list:
        return []
    statement = select(UserDB).where(UserDB.role.in_(role_list))
    return list(db.exec(statement).all())


def list_all_users(db: Session) -> List[UserDB]:
    return list(db.exec(select(UserDB)).all())


def email_taken(
    db: Session,
    email: str,
    exclude_user_id: Optional[int] = None,
) -> bool:
    statement = select(UserDB).where(UserDB.email == email)
    if exclude_user_id is not None:
        statement = statement.where(UserDB.id != exclude_user_id)
    return db.exec(statement).first() is not None


def search_users(
    db: Session,
    search_term: str,
    skip: int = 0,
    limit: int = 100,
) -> List[UserDB]:
    statement = (
        select(UserDB)
        .where(
            (UserDB.name.contains(search_term)) | (UserDB.email.contains(search_term))
        )
        .offset(skip)
        .limit(limit)
    )
    return list(db.exec(statement).all())

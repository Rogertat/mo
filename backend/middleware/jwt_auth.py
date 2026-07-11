import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError, jwt
from sqlmodel import Session, select

from db.engine import get_db
from models import UserDB

load_dotenv()

_bearer = HTTPBearer(auto_error=False)


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY")
    if secret and str(secret).strip():
        return str(secret).strip()
    raise RuntimeError(
        "JWT signing secret is not configured. Set JWT_SECRET or SECRET_KEY in the environment "
        "for every backend instance that issues or validates API tokens."
    )


def create_access_token(*, sub: str, expires_minutes: int = 60 * 24) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def _decode_token(token: str) -> dict:
    return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])


_user_schema_checked = False


def _ensure_user_schema(db: Session) -> None:
    """
    Best-effort schema migration for existing deployments:
    add is_active to users table if missing.
    """
    global _user_schema_checked
    if _user_schema_checked:
        return

    try:
        # SQLAlchemy inspection works for both MySQL and SQLite.
        from sqlalchemy import inspect, text

        insp = inspect(db.get_bind())
        cols = {c["name"] for c in insp.get_columns("users")}

        statements = []
        dialect = insp.bind.dialect.name

        if "is_active" not in cols:
            if dialect == "sqlite":
                statements.append('ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1')
            else:
                statements.append('ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1')

        for stmt in statements:
            db.exec(text(stmt))
        if statements:
            db.commit()
    except Exception:
        # If migration fails, continue; endpoints may still work on fresh DBs.
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _user_schema_checked = True


def resolve_user_from_token(token: str, db: Session) -> UserDB:
    """Decode a JWT and return the corresponding active user."""
    _ensure_user_schema(db)

    normalized = str(token or "").replace("Bearer ", "").strip()
    if not normalized:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    try:
        payload = _decode_token(normalized)
        sub = payload.get("sub")
        if not sub:
            raise HTTPException(status_code=401, detail="Invalid token")
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        user_id = int(sub)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token subject")

    user = db.exec(select(UserDB).where(UserDB.id == user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if getattr(user, "is_active", True) is not True:
        raise HTTPException(status_code=401, detail="User is inactive")
    return user


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> UserDB:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    return resolve_user_from_token(creds.credentials, db)


def get_optional_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> Optional[UserDB]:
    if not creds or not creds.credentials:
        return None
    try:
        return get_current_user(creds=creds, db=db)
    except HTTPException:
        return None

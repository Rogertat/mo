import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from db.engine import get_db
from models import UserDB

load_dotenv()

_bearer = HTTPBearer()


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY")
    if not secret or not str(secret).strip():
        raise RuntimeError("JWT_SECRET or SECRET_KEY must be configured")
    return str(secret).strip()


def create_access_token(*, sub: str, expires_minutes: int = 60 * 24) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> UserDB:
    normalized = str(creds.credentials or "").replace("Bearer ", "").strip()
    payload = jwt.decode(normalized, _jwt_secret(), algorithms=["HS256"])
    user = db.exec(select(UserDB).where(UserDB.id == int(payload["sub"]))).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return user

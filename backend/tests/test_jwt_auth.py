import pytest
from unittest.mock import MagicMock

from fastapi.security import HTTPAuthorizationCredentials

from middleware.jwt_auth import create_access_token, get_current_user, _jwt_secret


def test_jwt_secret_requires_configuration(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        _jwt_secret()


def test_create_and_resolve_access_token(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-for-jwt-auth")

    user = MagicMock()
    user.id = 42
    user.is_active = True

    db = MagicMock()
    db.exec.return_value.first.return_value = user

    token = create_access_token(sub=str(user.id))
    resolved = get_current_user(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
        db,
    )
    assert resolved.id == user.id


def test_reject_non_jwt_token(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-for-jwt-auth")
    from jwt import InvalidTokenError

    db = MagicMock()
    with pytest.raises(InvalidTokenError):
        get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="demo-token-12345"),
            db,
        )

"""Compat shim — canonical module is ``middleware.jwt_auth``."""
from middleware.jwt_auth import *  # noqa: F401,F403
from middleware.jwt_auth import (  # noqa: F401
    _bearer,
    _jwt_secret,
    create_access_token,
    get_current_user,
    get_optional_current_user,
    resolve_user_from_token,
)

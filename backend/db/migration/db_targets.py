"""Shared DEV/TEST DB settings for one-off migration scripts.

Passwords must come from the environment — never commit secrets.

Required at connect time:
  DEV_DB_PASSWORD, TEST_DB_PASSWORD

Optional (have non-secret defaults):
  DEV_DB_HOST, DEV_DB_PORT, DEV_DB_USER, DEV_DB_NAME
  TEST_DB_HOST, TEST_DB_PORT, TEST_DB_USER, TEST_DB_NAME
"""

from __future__ import annotations

import os
from typing import Any, Mapping


def source_db() -> dict[str, Any]:
    """Dev DB connection kwargs for pymysql / SQLAlchemy."""
    return {
        "host": os.getenv("DEV_DB_HOST", "10.100.21.222"),
        "port": int(os.getenv("DEV_DB_PORT", "3306")),
        "user": os.getenv("DEV_DB_USER", "karthickvel"),
        "password": str(os.getenv("DEV_DB_PASSWORD") or "").strip(),
        "database": os.getenv("DEV_DB_NAME", "acc_xdr"),
    }


def target_db() -> dict[str, Any]:
    """Test/live target DB connection kwargs for pymysql / SQLAlchemy."""
    return {
        "host": os.getenv("TEST_DB_HOST", "10.100.21.234"),
        "port": int(os.getenv("TEST_DB_PORT", "3306")),
        "user": os.getenv("TEST_DB_USER", "jothi"),
        "password": str(os.getenv("TEST_DB_PASSWORD") or "").strip(),
        "database": os.getenv("TEST_DB_NAME", "acc_xdr"),
    }


def require_db_password(config: Mapping[str, Any], *, label: str, env_var: str) -> None:
    """Exit with a clear message when a password was not provided via env."""
    if str(config.get("password") or "").strip():
        return
    raise SystemExit(
        f"Missing {label} DB password. Set {env_var} in the shell or backend/.env "
        "before running this script."
    )

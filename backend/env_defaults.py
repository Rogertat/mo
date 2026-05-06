"""
Fallback values when environment variables are unset or blank.

Load order: os.environ first; if missing/empty, use the built-in defaults below.
Prefer setting real secrets in `.env` in production rather than relying on code defaults.
"""

from __future__ import annotations

import os
from typing import Optional


def _first_non_blank(*values: Optional[str]) -> str:
    for v in values:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            return s
    return ""


# --- Built-in defaults (mirror typical demo / internal deployment) ---
_DEFAULT_AEP_SANDBOX_NAME = "xerago3"
_DEFAULT_SMTP_HOST = "xmail.xerago.com"
_DEFAULT_SMTP_PORT = 465
_DEFAULT_SMTP_USERNAME = "truemeasure.support@xerago.com"
_DEFAULT_SMTP_PASSWORD = "Xmail$531"
_DEFAULT_FROM_EMAIL = "truemeasure.support@xerago.com"
_DEFAULT_FROM_NAME = "TrueMeasure Support Team"
_DEFAULT_APPLICATION_URL = "https://autoanalyticsdemo.xerago.com"


def env_aep_sandbox_name() -> str:
    return _first_non_blank(os.getenv("AEP_SANDBOX_NAME"), _DEFAULT_AEP_SANDBOX_NAME)


def env_application_url() -> str:
    return _first_non_blank(os.getenv("APPLICATION_URL"), _DEFAULT_APPLICATION_URL).rstrip("/")


def env_from_name() -> str:
    return _first_non_blank(os.getenv("FROM_NAME"), _DEFAULT_FROM_NAME)


def env_smtp_settings() -> dict[str, str | int]:
    host = _first_non_blank(os.getenv("SMTP_HOST"), _DEFAULT_SMTP_HOST)
    port_raw = _first_non_blank(os.getenv("SMTP_PORT"), str(_DEFAULT_SMTP_PORT))
    try:
        port = int(port_raw)
    except ValueError:
        port = _DEFAULT_SMTP_PORT
    username = _first_non_blank(os.getenv("SMTP_USERNAME"), _DEFAULT_SMTP_USERNAME)
    password = _first_non_blank(os.getenv("SMTP_PASSWORD"), _DEFAULT_SMTP_PASSWORD)
    from_email = _first_non_blank(os.getenv("FROM_EMAIL"), username, _DEFAULT_FROM_EMAIL)
    from_name = env_from_name()
    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "from_email": from_email,
        "from_name": from_name,
    }

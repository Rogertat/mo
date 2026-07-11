"""Compat shim — exceptions live in ``middleware.exceptions`` (monitoring is logging-only)."""
from middleware.exceptions import *  # noqa: F401,F403

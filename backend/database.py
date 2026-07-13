"""Compat shim — canonical engine/session lives in ``db.engine``.

Keep until Step 2.8 (shim cleanup). Prefer ``from db.engine import get_db``.
"""
from db.engine import *  # noqa: F401,F403

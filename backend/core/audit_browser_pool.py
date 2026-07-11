"""Compat shim — canonical module is ``core.browser.pool``."""
from core.browser.pool import *  # noqa: F401,F403
from core.browser import pool as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

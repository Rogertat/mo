"""Compat shim — canonical module is ``core.browser.audit_browser``."""
from core.browser.audit_browser import *  # noqa: F401,F403
from core.browser import audit_browser as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

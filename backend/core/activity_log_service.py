"""Compat shim — canonical module is ``core.governance.activity_log``."""
from core.governance.activity_log import *  # noqa: F401,F403
from core.governance import activity_log as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

"""Compat shim — canonical module is ``core.validate.xrapper``."""
from core.validate.xrapper import *  # noqa: F401,F403
from core.validate import xrapper as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

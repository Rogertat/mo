"""Compat shim — canonical module is ``core.platform.launch.rollback``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.launch.rollback")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

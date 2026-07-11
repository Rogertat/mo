"""Compat shim — canonical module is ``core.audit.real_time_monitor``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.real_time_monitor")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

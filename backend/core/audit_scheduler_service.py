"""Compat shim — canonical module is ``core.audit.scheduler``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.scheduler")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

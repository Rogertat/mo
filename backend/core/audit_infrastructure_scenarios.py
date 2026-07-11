"""Compat shim — canonical module is ``core.audit.infrastructure_scenarios``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.infrastructure_scenarios")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

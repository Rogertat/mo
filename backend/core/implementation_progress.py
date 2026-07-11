"""Compat shim — canonical module is ``core.governance.implementation_progress``."""
import importlib as _importlib

_mod = _importlib.import_module("core.governance.implementation_progress")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

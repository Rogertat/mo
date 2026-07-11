"""Compat shim — canonical module is ``core.governance.project``."""
import importlib as _importlib

_mod = _importlib.import_module("core.governance.project")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

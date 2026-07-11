"""Compat shim — canonical module is ``core.deploy.readiness``."""
import importlib as _importlib

_mod = _importlib.import_module("core.deploy.readiness")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

"""Compat shim — canonical module is ``core.deploy.bundle``."""
import importlib as _importlib

_mod = _importlib.import_module("core.deploy.bundle")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

"""Compat shim — canonical module is ``core.heal.aep.plan``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.aep.plan")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

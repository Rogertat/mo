"""Compat shim — canonical module is ``core.heal.launch.deploy.rules``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.launch.deploy.rules")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

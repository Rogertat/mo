"""Compat shim — canonical module is ``core.heal.launch.core.deploy_plan``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.launch.core.deploy_plan")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

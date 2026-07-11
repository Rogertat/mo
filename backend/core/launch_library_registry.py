"""Compat shim — canonical module is ``core.platform.launch.library_registry``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.launch.library_registry")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

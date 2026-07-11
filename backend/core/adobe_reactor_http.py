"""Compat shim — canonical module is ``core.platform.launch.reactor_client``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.launch.reactor_client")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

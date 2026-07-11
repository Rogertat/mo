"""Compat shim — canonical module is ``core.platform.launch.error_messages``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.launch.error_messages")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

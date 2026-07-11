"""Compat shim — canonical module is ``core.quick_scan.launcher_detection``."""
import importlib as _importlib

_mod = _importlib.import_module("core.quick_scan.launcher_detection")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

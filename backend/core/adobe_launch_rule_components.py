"""Compat shim — canonical module is ``core.platform.launch.rule_components``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.launch.rule_components")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

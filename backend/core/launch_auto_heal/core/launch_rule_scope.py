"""Compat shim — canonical module is ``core.heal.launch.core.launch_rule_scope``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.launch.core.launch_rule_scope")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

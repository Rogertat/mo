"""Compat shim — canonical module is ``core.heal.interaction_defaults``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.interaction_defaults")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

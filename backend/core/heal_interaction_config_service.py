"""Compat shim — canonical module is ``core.heal.interaction_config``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.interaction_config")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

"""Compat shim — canonical module is ``core.interaction.page404_engine``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.page404_engine")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

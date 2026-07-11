"""Compat shim — canonical module is ``core.interaction.cta_engine``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.cta_engine")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

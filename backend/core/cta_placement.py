"""Compat shim — canonical module is ``core.interaction.cta_placement``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.cta_placement")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

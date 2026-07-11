"""Compat shim — canonical module is ``core.interaction.probes.internal_search_probe``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes.internal_search_probe")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

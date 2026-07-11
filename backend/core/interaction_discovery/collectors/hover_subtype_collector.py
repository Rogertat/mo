"""Compat shim — canonical module is ``core.interaction.discovery.collectors.hover_subtype_collector``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.discovery.collectors.hover_subtype_collector")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

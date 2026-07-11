"""Compat shim — canonical module is ``core.interaction.discovery.discovery_engine``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.discovery.discovery_engine")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})

"""Compat shim — canonical module is ``core.interaction.discovery.engine_hooks``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.discovery.engine_hooks")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
